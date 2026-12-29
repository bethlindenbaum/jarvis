"""Opt-in text chat. Only the fixed starter can ever be resumed."""
import asyncio
from contextlib import AsyncExitStack
import signal
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import config
from wayne.actions import planner, review
from wayne.routing.diagnostics import Observer, handle_routing
from wayne.actions.history import ActionHistory
from wayne.actions.terminal import handle_simulation
from wayne.memory import handoff
from wayne.brain import ModelError, Reply
from wayne.providers.codex_adapter import open_server
from wayne.memory.local_recall import approved_request, confirm, handle_local
from wayne.memory.memory import show_context, show_history, show_tokens
from personality import ASSISTANT_NAME, USER_NAME, PERSONALITY, COMMUNICATION, CODEX_STYLE

STARTER = Path(__file__).resolve().parents[2] / "data" / "codex-starter-id"
CHECK = "Wayne text-only readiness check. Reply only READY."
RULES = PERSONALITY + "\n" + COMMUNICATION + """
Answer the last user message in the supplied dialogue as the assistant.
This is text-only chat. No local memories, tools, files, or actions are available.
Never claim to have accessed or changed anything. Admit uncertainty."""


def verify(thread, tid):
    turns = thread["turns"]
    if (thread["id"] != tid or thread["environments"] != [] or len(turns) != 1
            or turns[0]["status"] != "completed"):
        raise ModelError("Starter thread is not isolated.")
    items = turns[0]["items"]
    if ([i["type"] for i in items] != ["userMessage", "agentMessage"]
            or len(items[0]["content"]) != 1 or items[0]["content"][0]["text"] != CHECK
            or items[1]["text"].strip() != "READY"):
        raise ModelError("Unexpected starter content.")
    turn_id = turns[0].get("id")
    if not isinstance(turn_id, str) or not turn_id.strip():
        raise ModelError("Invalid starter turn ID.")
    return turn_id


async def check_source(server, tid):
    result = await server.call("thread/read", threadId=tid, includeTurns=True)
    return verify(result["thread"], tid)


async def prepare(server, tid, cwd, *, model=None):
    result = await server.call("thread/resume", threadId=tid, cwd=cwd,
                               sandbox="read-only", approvalPolicy="never",
                               modelProvider="openai", developerInstructions=RULES,
                               **({"model": model} if model else {}))
    if model and result["model"] != model:
        raise ModelError("Unexpected Codex model.")
    if (result["thread"]["id"] != tid or result["sandbox"]["type"] != "readOnly"
            or result["sandbox"]["networkAccess"] is not False
            or result["modelProvider"] != "openai" or result["approvalPolicy"] != "never"):
        raise ModelError("Unexpected Codex permissions.")
    # Resume can restore the default local environment. Clear it before any prompt.
    await server.call("thread/settings/update", threadId=tid, environments=[])
    return await check_source(server, tid), result["model"]


async def sample(server, tid, turn, dialogue, *, effort=None):
    if await check_source(server, tid) != turn:
        raise ModelError("Starter changed.")
    # Never submit user text as a tool-capable turn or inject it into saved history.
    prompt = (f"Configured names: user = {USER_NAME}, assistant = {ASSISTANT_NAME}. "
              f"Reply as the assistant to the last user message in this dialogue. {CODEX_STYLE}\n"
              + json.dumps(dialogue, ensure_ascii=False))
    result = await server.call("thread/sample", threadId=tid, expectedTurnId=turn,
                               disableMcp=True, prompt=prompt,
                               **({"effort": effort} if effort else {}))
    if result["sourceTurnId"] != turn or await check_source(server, tid) != turn:
        raise ModelError("Unexpected Codex source.")
    text = result.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ModelError("No text returned. Tool requests are unsupported.")
    return Reply(text.strip(), (result.get("inputTokens"), result.get("outputTokens")), False)


class Connection:
    """Keep dialogue outside the transport so a broken server can be discarded."""
    def __init__(self, tid):
        self.tid = tid
        self.stack = AsyncExitStack()
        self.server = None

    async def close(self):
        self.server = None
        await self.stack.aclose()

    async def connect(self, *, model=None):
        cwd = self.stack.enter_context(TemporaryDirectory())
        server = await self.stack.enter_async_context(open_server(cwd, experimental=True))
        async with asyncio.timeout(30):
            self.turn, self.model = await prepare(server, self.tid, cwd, model=model)
        self.server = server

    async def ask(self, request):
        async with asyncio.timeout(120):
            return await sample(self.server, self.tid, self.turn, request)


FAILURES = (ModelError, OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)


def report_failure(error):
    if isinstance(error, ModelError):
        print(f"Codex unavailable. {error}")
    elif isinstance(error, TimeoutError):
        print("Codex timed out.")
    elif isinstance(error, OSError):
        print("Connection to the Codex app server failed.")
    else:
        print("Unexpected Codex response. Could not verify isolation.")


async def interruptible(connection, request):
    # During inference Ctrl+C cancels only the pending request, not asyncio.run.
    task = asyncio.create_task(connection.ask(request))
    loop = asyncio.get_running_loop()
    previous = signal.signal(signal.SIGINT, lambda *_: loop.call_soon_threadsafe(task.cancel))
    try:
        return await task
    except asyncio.CancelledError:
        if asyncio.current_task().cancelling():
            raise
        raise ModelError("Request interrupted. No reply added.") from None
    finally:
        signal.signal(signal.SIGINT, previous)


async def chat(action_history, observer=None):
    """Return keep, local or exit. Never receive the local conversation."""
    if not STARTER.is_file():
        print("Codex unavailable. No approved starter thread configured.")
        return "keep"
    print("Codex sends Wayne's persona, names and this new chat to OpenAI using your "
          "Codex allowance. Switching clears the current chat. Local context stays private unless you approve /share or /resume.")
    if not confirm("Switch to Codex?"):
        return "keep"
    connection = None
    try:
        try:
            connection = Connection(STARTER.read_text().strip())
            await connection.connect()
        except FAILURES as error:
            report_failure(error)
            print("Still on Ollama. Current chat preserved.")
            return "keep"
        print(f"Codex ({connection.model}) · fresh text-only chat. /provider ollama to return.")
        return await dialogue_loop(connection, action_history, observer)
    finally:
        if connection:
            await connection.close()


def bounded_request(history, text, note):
    """Keep the newest contiguous complete exchanges and the entire new question."""
    prefix = [dict(role="user", content=handoff.background(note))] if note else []
    latest = dict(role="user", content=text)
    request = prefix + [latest]
    def size(items):
        return len(json.dumps(items, ensure_ascii=False).encode())
    if size(request) > config.CODEX_DIALOGUE_BYTES:
        return None
    recent = []
    for end in range(len(history), max(0, len(history) - 2 * config.CODEX_HISTORY_PAIRS), -2):
        pair = history[end - 2:end]
        candidate = prefix + pair + recent + [latest]
        if size(candidate) > config.CODEX_DIALOGUE_BYTES:
            break
        recent = pair + recent
        request = candidate
    return request


async def dialogue_loop(connection, action_history=None, observer=None):
    from contextlib import closing
    from wayne.desktop.chat import DesktopChat
    with closing(DesktopChat()) as desktop:
        return await _dialogue_loop(connection, action_history, observer, desktop)


async def _dialogue_loop(connection, action_history, observer, desktop):
    observer = observer or Observer()
    observer.reset()
    if action_history is None:
        action_history = ActionHistory()
    pending = None
    history = []
    file_choice = None
    held = handoff.HeldQuestion()
    note = None
    pairs_since_resume = 0
    context = usage = None
    while True:
        status = "Codex" if connection.server else "Codex paused"
        try:
            text = input(f"You [{status}]: ").strip()
        except EOFError:
            return "exit"
        except KeyboardInterrupt:
            file_choice = None
            print("Input cancelled.")
            continue
        if not text:
            continue
        if desktop.handle(text):
            file_choice = None
            continue
        if " ".join(text.casefold().split()) == "/routing trial":
            print("Start /routing trial from Ollama. /provider ollama clears this Codex chat.")
            continue
        if handle_routing(text, observer):
            continue
        if file_choice is not None:
            choice, file_choice = file_choice, None
            if choice.handle(text):
                continue
        if text.split()[0].casefold() == "/review":
            if not connection.server:
                print("Codex paused. Nothing sent.")
                continue
            review_request = review.prepare(text, "Codex (OpenAI)")
            if review_request is None:
                continue
            pending = None
            try:
                review.report(await interruptible(connection, review_request))
            except FAILURES as error:
                report_failure(error)
                await connection.close()
                print("Review unavailable. Use /reconnect. No automatic retry.")
            finally:
                review_request = None
            continue
        if text.split()[0].casefold() == "/propose":
            question = planner.proposal_request(text)
            if not isinstance(question, str):
                file_choice = question
                continue
            if not connection.server:
                print("Codex paused. Nothing sent.")
                continue
            print("Send the request below with the two Falcon filenames and brief demo descriptions. No file contents.")
            print(question)
            if not confirm("Send this proposal request to Codex?"):
                print("Nothing sent.")
                continue
            pending = None
            try:
                suggestion = await interruptible(connection, planner.cloud_message(question))
            except FAILURES as error:
                report_failure(error)
                await connection.close()
                print("Proposal unavailable. Use /reconnect. Nothing was read.")
                continue
            file_choice = planner.finish(question, suggestion)
            continue
        if handle_simulation(text, action_history):
            continue
        if text.casefold() == "/resend" and held.text and not connection.server:
            print("Question still held. Use /reconnect before /resend.")
            continue
        text = held.resolve(text, "Codex", note)
        if text is None:
            continue
        command = " ".join(text.casefold().split())
        if command == "exit":
            return "exit"
        if command == "/provider ollama":
            return "local"
        request = None
        one_time = False
        if command in ("/provider", "/provider codex"):
            print(f"{status} ({connection.model}) · text only")
        elif command == "/clear":
            observer.reset()
            history.clear()
            pending = None
            note = None
            context = usage = None
            print("Conversation cleared.")
        elif command.split()[0] == "/handoff":
            handoff.save_note(text, history)
        elif command in ("/retry", "/reconnect"):
            if command == "/retry" and pending is None:
                print("No ordinary request to retry.")
                continue
            if not connection.server:
                try:
                    await connection.connect()
                except FAILURES as error:
                    report_failure(error)
                    await connection.close()
                    continue
            if command == "/reconnect":
                print("Connected. No message sent.")
                continue
            request = pending
        elif command == "/resume":
            pending = None
            approved = handoff.resume_note(cloud=True)
            if approved:
                note = approved
                pairs_since_resume = 0
        elif command == "/history":
            show_history(history)
        elif command == "/context":
            show_context(context)
        elif command == "/tokens":
            show_tokens(usage)
        else:
            one_time = command.split()[0] == "/share"
            if one_time:
                if not connection.server:
                    print("Use /reconnect before sharing again.")
                    continue
                request = approved_request(text)
                if not request:
                    continue
            elif text.startswith("/") and command not in ("/memory", "/memories"):
                print("Use /memories, /simulate, /propose, /review, /routing, /actions, /share ID question or /provider ollama. No message sent.")
                continue
            elif handle_local(text):
                continue
            else:
                if not connection.server:
                    print("Nothing sent. Use /reconnect, /retry or /provider ollama.")
                    continue
                request = bounded_request(history, text, note)
                # With a note, the first and last items surround complete pairs.
                if note and request and handoff.expired(pairs_since_resume, (len(request) - 2) // 2):
                    held.text = text
                    note = pending = None
                    continue
            if not request or len(json.dumps(request, ensure_ascii=False).encode()) > config.CODEX_DIALOGUE_BYTES:
                print("Message too long. Please split it into smaller parts. Nothing sent.")
                continue
        if request is None:
            continue
        pending = None if one_time else request
        try:
            reply = await interruptible(connection, request)
        except FAILURES as error:
            report_failure(error)
            await connection.close()
            print("Completed turns kept. No automatic retry. Use /reconnect or /provider ollama.")
            if pending:
                print("Use /retry to resend the failed request. It may already have used allowance.")
            else:
                print("Repeat /share after reconnecting to approve a new request.")
            continue
        pending = None
        context, usage = request, reply.usage
        if not one_time:
            if note:
                pairs_since_resume += 1
            retained = request[1:] if note else request
            if len(retained) - 1 < len(history):
                print("Older exchanges omitted from Codex context.")
            history = retained + [dict(role="assistant", content=reply.text)]
        print(f"{ASSISTANT_NAME}: {reply.text}")

        if not one_time:
            if note or command == "/retry":
                observer.reset()
            else:
                observer.completed(text, "codex")
