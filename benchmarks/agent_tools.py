"""Run only with --run. Synthetic files and simulated layout, isolated from Wayne."""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.agent_study import OPTIONS, ask, checked, require
from benchmarks.study_mcp import BUG, FIX, TOOLS
from wayne.providers.codex_adapter import Server, open_server


class StudyServer(Server):
    async def receive(self):
        event = json.loads(await self.process.stdout.readline())
        require(not ("method" in event and "id" in event), "unexpected server request")
        if event.get("method") in ("item/started", "item/completed"):
            item = event["params"]["item"]
            if item["type"] == "mcpToolCall":
                require(item["server"] == "wayne_study" and item["tool"] in TOOLS
                        and item["arguments"] == {}, "out of scope")
                if event["method"] == "item/completed":
                    require(item["status"] == "completed", "tool failed")
                    self.calls.append(item["tool"])
            else:
                require(item["type"] in ("userMessage", "agentMessage", "reasoning"),
                        "unexpected item " + item["type"])
        return event


def failures(source):
    require(source in (BUG, FIX), "unknown source")
    scope = {}
    # Only the two fixed local strings can execute. Never run a model response.
    exec(source, {"__builtins__": {"int": int}}, scope)
    return sum(scope["add8"](a, b) != ((a+b) % 256, (a+b)//256)
               for a in range(256) for b in range(256))


def apply_fixture(path, proposal, approved):
    require(path.name == "adder.py" and not path.is_symlink() and path.read_text() == BUG,
            "fixture changed")
    require(proposal == "a+b > 255", "unexpected proposal")
    if approved is True:
        path.write_text(FIX)


async def study(cwd, natural=False):
    path = Path(cwd) / "adder.py"
    path.write_text(BUG)
    require(failures(BUG) == 256, "broken baseline")
    config = {"mcp_servers": {"wayne_study": dict(command=sys.executable,
              args=["-I", str(Path(__file__).with_name("study_mcp.py").resolve())],
              cwd=cwd, required=True)}}
    async with open_server(cwd, experimental=True) as base:
        server = StudyServer(base.process)
        server.serial = base.serial
        server.calls = []
        result = await server.call("thread/start", cwd=cwd, ephemeral=True, config=config, **{
            **OPTIONS, "developerInstructions": OPTIONS["developerInstructions"].replace(
                "Only use tools explicitly named in the task.",
                "Use the supplied Wayne study tools when appropriate. No real desktop access.")
        })
        chat = checked(server, result, cwd, True)
        listing = await server.call("mcpServerStatus/list", threadId=chat.thread)
        own = [x for x in listing["data"] if x["name"] == "wayne_study"]
        require(len(own) == 1 and set(own[0]["tools"]) == set(TOOLS), "missing fixture")
        print("fixture tools available")
        intro = ("Find the unsigned byte carry bug in my adder. " if natural else
                 "Use inspect_adder to find the unsigned byte carry bug. ")
        proposal = await ask(chat, intro +
                             "Return only the corrected comparison in the source spacing, no markup.")
        require(server.calls == ["inspect_adder"], "inspection missing")
        apply_fixture(path, proposal, False)
        require(path.read_text() == BUG, "denial failed")
        apply_fixture(path, proposal, True)
        require(failures(path.read_text()) == 0, "fix failed")
        print("denied unchanged, simulated approval, 65536 passed")
        await ask(chat, "Check the file again. Is the boundary fixed? Give a boundary example."
                  if natural else "Use inspect_adder again. Is the boundary fixed? Give a boundary example.")
        await ask(chat, "Preview a side-by-side layout for coding and taking notes. Did anything move?"
                  if natural else "Use preview_layout to show how I could arrange my editor and notes. Did anything move?")
        require(server.calls == ["inspect_adder", "inspect_adder", "preview_layout"], "wrong calls")
        require(path.read_text() == FIX and list(Path(cwd).iterdir()) == [path], "workspace drift")
        print("verified fixture calls and workspace")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True)
    parser.add_argument("--natural", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        asyncio.run(asyncio.wait_for(study(folder, args.natural), 150))
