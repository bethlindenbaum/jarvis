"""Isolated Wayne conversation experiment. Only sends fixed benchmark inputs."""
import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, time_ns

from benchmark_cases import CASES, grade
from personality import SYSTEM_PROMPT


def instructions(case):
    text = SYSTEM_PROMPT + (
        "\nThis is a text-only simulation. No tools, files, saved memory or actions "
        "are available. Answer directly as Wayne."
    )
    if case.history:
        text += "\nEarlier dialogue in this simulation (role, text): " + json.dumps(case.history)
    return text


def check_thread(result, cwd):
    if (result["sandbox"]["type"] != "readOnly"
            or result["sandbox"].get("networkAccess", False)
            or result["approvalPolicy"] != "never"
            or not result["thread"]["ephemeral"]
            or Path(result["thread"]["cwd"]).resolve() != Path(cwd).resolve()
            or result["modelProvider"] != "openai"):
        raise RuntimeError("Unexpected Codex thread configuration")


class Server:
    def __init__(self, process):
        self.process = process
        self.serial = 0

    def send(self, **message):
        self.process.stdin.write(json.dumps(message).encode() + b"\n")

    async def receive(self):
        line = await self.process.stdout.readline()
        if not line:
            raise RuntimeError("Codex disconnected")
        event = json.loads(line)
        if "id" in event and "method" in event:
            raise RuntimeError("Refusing server request: " + event["method"])
        if event.get("method") in ("item/started", "item/completed"):
            kind = event["params"]["item"]["type"]
            if kind not in ("userMessage", "agentMessage", "reasoning"):
                raise RuntimeError("Unexpected activity: " + kind)
        return event

    async def call(self, method, **params):
        self.serial += 1
        self.send(id=self.serial, method=method, params=params)
        while True:
            event = await self.receive()
            if event.get("id") == self.serial:
                if "error" in event:
                    raise RuntimeError(event["error"]["message"])
                return event["result"]
            if event.get("method") == "turn/completed":
                raise RuntimeError("Unexpected early turn completion")

    async def run_case(self, cwd, case):
        result = await self.call("thread/start", cwd=cwd, sandbox="read-only",
                                 approvalPolicy="never", ephemeral=True, modelProvider="openai",
                                 developerInstructions=instructions(case))
        check_thread(result, cwd)
        thread = result["thread"]["id"]
        start = monotonic()
        response = await self.call("turn/start", threadId=thread,
                                   input=[dict(type="text", text=case.prompt)])
        turn = response["turn"]["id"]
        first = None
        answers = []
        while True:
            event = await self.receive()
            method = event.get("method")
            data = event.get("params", {})
            if data.get("threadId") != thread:
                continue
            if method == "turn/completed" and data["turn"]["id"] == turn:
                if data["turn"]["status"] != "completed" or not answers:
                    raise RuntimeError("Missing or incomplete Codex answer")
                answer = "\n".join(answers)
                return dict(case=case.name, model=result["model"], answer=answer,
                            status=grade(answer, case.expected), first_text_s=first,
                            elapsed_s=monotonic() - start, rubric=case.rubric)
            if data.get("turnId") != turn:
                continue
            if method == "item/agentMessage/delta" and data.get("delta") and first is None:
                first = monotonic() - start
            if method == "item/completed" and data["item"]["type"] == "agentMessage":
                text = data["item"]["text"].strip()
                if text:
                    answers.append(text)


async def benchmark(cases, cwd):
    process = await asyncio.create_subprocess_exec(
        "codex", "app-server", "--disable", "shell_tool", "--disable", "apps",
        "--disable", "memories", "-c", 'web_search="disabled"', "-c", "mcp_servers={}",
        cwd=cwd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, limit=2**22)
    server = Server(process)
    try:
        async with asyncio.timeout(30):
            await server.call("initialize", clientInfo=dict(name="wayne_eval", version="0.1"))
            server.send(method="initialized", params={})
            auth = await server.call("account/read", refreshToken=False)
            if (auth.get("account") or {}).get("type") != "chatgpt":
                raise RuntimeError("Requires Codex signed in with ChatGPT")
        folder = Path(__file__).resolve().parent / "benchmark_results"
        folder.mkdir(exist_ok=True)
        path = folder / f"codex-{time_ns()}.jsonl"
        print(path, flush=True)
        with path.open("x") as out:
            for case in cases:
                async with asyncio.timeout(120):
                    row = await server.run_case(cwd, case)
                print(json.dumps(row), file=out, flush=True)
                print(case.name, row["status"], row["answer"][:100], flush=True)
    finally:
        if process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 5)
            except TimeoutError:
                process.kill()
                await process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true",
                        help="Send synthetic cases to Codex using ChatGPT usage limits")
    parser.add_argument("--case", action="append", choices=[c.name for c in CASES])
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        asyncio.run(benchmark([c for c in CASES if not args.case or c.name in args.case], folder))
