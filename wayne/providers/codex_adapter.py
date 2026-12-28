"""Experimental Codex transport. Keep out of the provider registry until isolated."""
import asyncio
from contextlib import asynccontextmanager, suppress
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from wayne.brain import ModelError, Reply
from personality import SYSTEM_PROMPT


BUNDLED_CLI = Path("/Applications/ChatGPT.app/Contents/Resources/"
                   "codex-cli/CodexCLI.app/Contents/MacOS/codex")


def codex_executable():
    # The desktop app adds this directory to its own PATH, not to Terminal's.
    for candidate in (BUNDLED_CLI, "codex"):
        executable = shutil.which(str(candidate))
        if executable:
            return str(Path(executable).absolute())
    raise ModelError("Codex CLI not found in ChatGPT.app or on PATH.")


def check_thread(result, cwd):
    if (result["sandbox"]["type"] != "readOnly"
            or result["sandbox"].get("networkAccess") is not False
            or result["approvalPolicy"] != "never"
            or result["thread"]["ephemeral"] is not True
            or Path(result["thread"]["cwd"]).resolve() != Path(cwd).resolve()
            or result["modelProvider"] != "openai"):
        raise ModelError("Unexpected Codex thread configuration")


class UsageLimit(ModelError):
    """Included usage has been exhausted."""


class RateLimit(ModelError):
    """Temporary request throttling."""


def rpc_error(method, error):
    """Expose actionable categories without echoing provider text or user input."""
    code = error.get("code")
    detail = json.dumps(error.get("data", {})).casefold() + " " + str(error.get("message", "")).casefold()
    if any(m in detail for m in ("usagelimitexceeded", "usage_limit_reached", "usage limit", "quota exceeded")):
        return UsageLimit("Codex usage limit reached. Wait for your allowance to reset.")
    if code == 429 or any(m in detail for m in ("ratelimitexceeded", "rate_limit", "rate limit", "too many requests")):
        return RateLimit("Codex rate limited this request. Wait before retrying.")
    for markers, message in (
        (("serveroverloaded", "server overloaded"), "Codex is busy. Try again later."),
        (("unauthorized", "not signed in"), "Check your Codex sign-in."),
        (("connectionfailed", "connection refused", "network is unreachable", "failed to connect"),
         "Codex connection failed. Check your network."),
        (("timed out", "timeout"), "Codex timed out."),
    ):
        if any(marker in detail for marker in markers):
            return ModelError(message)
    return ModelError(f"Codex rejected {method} (code {code if isinstance(code, int) else 'unknown'}).")


class Server:
    def __init__(self, process):
        self.process = process
        self.serial = 0

    def send(self, **message):
        self.process.stdin.write(json.dumps(message).encode() + b"\n")

    async def receive(self):
        line = await self.process.stdout.readline()
        if not line:
            raise ModelError("Codex disconnected")
        event = json.loads(line)
        if "id" in event and "method" in event:
            raise ModelError("Refusing server request: " + event["method"])
        if event.get("method") in ("item/started", "item/completed"):
            kind = event["params"]["item"]["type"]
            if kind not in ("userMessage", "agentMessage", "reasoning"):
                raise ModelError("Unexpected activity: " + kind)
        return event

    async def call(self, method, **params):
        self.serial += 1
        self.send(id=self.serial, method=method, params=params)
        try:
            return await self._response(method)
        except asyncio.CancelledError:
            if method == "thread/sample":
                # Target only this sample. The session owner closes the transport next.
                try:
                    await asyncio.wait_for(self.call("thread/sample/cancel", requestId=self.serial), 2)
                except (ModelError, OSError, ValueError, KeyError, TypeError, AttributeError):
                    pass
            raise

    async def _response(self, method):
        while True:
            event = await self.receive()
            if event.get("id") == self.serial:
                if "error" in event:
                    raise rpc_error(method, event["error"])
                return event["result"]
            if event.get("method") == "turn/completed":
                raise ModelError("Unexpected early turn completion")

    async def interrupt(self, thread, turn):
        self.serial += 1
        self.send(id=self.serial, method="turn/interrupt",
                  params=dict(threadId=thread, turnId=turn))
        while True:
            event = await self.receive()
            if event.get("id") == self.serial and "error" in event:
                raise ModelError("Codex refused interruption")
            data = event.get("params", {})
            if (event.get("method") == "turn/completed" and data.get("threadId") == thread
                    and data["turn"]["id"] == turn):
                return data["turn"]["status"]

    async def start_thread(self, cwd, instructions):
        result = await self.call("thread/start", cwd=cwd, sandbox="read-only",
                                 approvalPolicy="never", ephemeral=True, modelProvider="openai",
                                 developerInstructions=instructions)
        check_thread(result, cwd)
        thread = result["thread"]["id"]
        return Conversation(self, thread, result["model"])


class Conversation:
    """One ephemeral thread. Discard it after any failed or cancelled turn."""
    def __init__(self, server, thread, model):
        self.server = server
        self.interrupt_status = None
        self.thread = thread
        self.model = model
        self.active = None
        self.ready = True
        self.first_text_s = None
        self.elapsed_s = None

    async def reply(self, prompt, *, timeout=120):
        if not self.ready:
            raise ModelError("Conversation busy or closed")
        self.ready = False
        self.first_text_s = self.elapsed_s = None
        try:
            async with asyncio.timeout(timeout):
                answer = await self._turn(prompt)
        except (TimeoutError, asyncio.CancelledError) as error:
            if self.active:
                # The owning context also tears down the server on exit.
                try:
                    self.interrupt_status = await asyncio.wait_for(
                        self.server.interrupt(self.thread, self.active), 3)
                except (ModelError, OSError, ValueError, KeyError, TypeError, AttributeError):
                    pass
            if isinstance(error, asyncio.CancelledError):
                raise
            raise ModelError("Codex timed out. Start a fresh conversation.") from error
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise ModelError("Invalid or interrupted Codex response") from error
        finally:
            self.active = None
        self.ready = True
        return Reply(answer, (None, None), False)

    async def _turn(self, prompt):
        thread = self.thread
        start = monotonic()
        response = await self.server.call("turn/start", threadId=thread,
                                   input=[dict(type="text", text=prompt)])
        turn = response["turn"]["id"]
        self.active = turn
        first = None
        answers = []
        while True:
            event = await self.server.receive()
            method = event.get("method")
            data = event.get("params", {})
            if data.get("threadId") != thread:
                continue
            if method == "turn/completed" and data["turn"]["id"] == turn:
                if data["turn"]["status"] != "completed" or not answers:
                    raise ModelError("Missing or incomplete Codex answer")
                answer = "\n".join(answers)
                self.first_text_s = first
                self.elapsed_s = monotonic() - start
                self.completed_turn = turn
                return answer
            if data.get("turnId") != turn:
                continue
            if method == "item/agentMessage/delta" and data.get("delta") and first is None:
                first = monotonic() - start
            if method == "item/completed" and data["item"]["type"] == "agentMessage":
                text = data["item"]["text"].strip()
                if text and data["item"].get("phase") != "commentary":
                    answers.append(text)


@asynccontextmanager
async def open_server(cwd, *, experimental=False):
    try:
        process = await asyncio.create_subprocess_exec(
            codex_executable(), "app-server", "--disable", "shell_tool", "--disable", "apps",
            "--disable", "memories", "--disable", "hooks", "--disable", "plugins",
            "--disable", "unified_exec", "--disable", "shell_snapshot", "-c", 'web_search="disabled"', "-c", "mcp_servers={}",
            cwd=cwd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=2**22)
    except OSError as error:
        raise ModelError("Could not start the Codex app server.") from error
    server = Server(process)
    try:
        try:
            async with asyncio.timeout(30):
                await server.call("initialize", clientInfo=dict(name="wayne_eval", version="0.1"),
                                  capabilities={"experimentalApi": experimental})
                server.send(method="initialized", params={})
                auth = await server.call("account/read", refreshToken=False)
                if (auth.get("account") or {}).get("type") != "chatgpt":
                    raise ModelError("Requires Codex signed in with ChatGPT")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise ModelError("Codex initialization failed.") from error
        yield server
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 5)
            except TimeoutError:
                with suppress(ProcessLookupError):
                    process.kill()
                await process.wait()


@asynccontextmanager
async def synthetic_chat():
    with TemporaryDirectory() as cwd:
        async with open_server(cwd) as server:
            async with asyncio.timeout(30):
                chat = await server.start_thread(cwd, SYSTEM_PROMPT + (
                    "\nSynthetic text-only conversation. No tools, actions, saved facts "
                    "or files are available. Respond directly as Wayne."))
            yield chat
