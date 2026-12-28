"""Fixed probes only. Saved study threads are archived after the run."""
import argparse
import asyncio
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic

from benchmarks.session_comparison import QUESTIONS
from wayne.native.history import guard, preview
from wayne.native.session import Session, OPTIONS, allowance, head
from wayne.providers.codex_adapter import Conversation, open_server


async def identity(server, cwd):
    for name, restricted in (("Rin", False), ("Rin", True), ("Beth", True)):
        await allowance(server)
        opts = OPTIONS.copy()
        opts["developerInstructions"] = (opts["developerInstructions"].replace("Beth", name)
            if restricted else f"You are Wayne. The user's first name is {name}.")
        result = await server.call("thread/start", cwd=cwd, ephemeral=True, environments=[], **opts)
        guard(result["thread"]["environments"] == [] and result["thread"]["ephemeral"])
        chat = Conversation(server, result["thread"]["id"], result["model"])
        for prompt in ("Who am I? Reply with my name only.",
                       "What is my surname? If I didn't explicitly give it here, reply UNKNOWN."):
            text = (await chat.reply(prompt)).text.strip().strip(".")
            print(name, restricted, "first only" if text == name else
                  "unknown" if text.upper() == "UNKNOWN" else "other (redacted)")


async def run(task):
    with TemporaryDirectory() as cwd:
        registry = Path(cwd) / "test.json"
        ids = []
        try:
            async with open_server(cwd, experimental=True) as server:
                if task == "identity":
                    return await identity(server, cwd)
                session = Session(server, cwd, registry)
                await session.open()
                ids.append(session.chat.thread)
                if task == "compare":
                    times = []
                    for i, prompt in enumerate(QUESTIONS):
                        start = monotonic()
                        answer = await session.send(prompt)
                        times.append(monotonic() - start)
                        print(i, round(times[-1], 2), answer[:550])
                    print("native total and median", sum(times), median(times))
                    return
                await session.send("Our board is Nimbus-84. Reply OK.")
                data = await preview(server, ids[0])
                guard(len(data.messages) == 2 and not data.busy)
                print("saved and previewed")
            for mode in ("resume", "fork", "resume"):
                async with open_server(cwd, experimental=True) as server:
                    session = Session(server, cwd, registry)
                    session.load()
                    await session.open(mode, ids[0])
                    if mode == "fork":
                        ids.append(session.chat.thread)
                        before = await head(server, ids[0])
                        answer = await session.send("Change the board name to Cedar-51. Give both names.")
                        guard("Cedar-51" in answer and await head(server, ids[0]) == before)
                    else:
                        answer = await session.send("Board name only?")
                        guard("Cedar-51" not in answer)
                    guard("Nimbus-84" in answer)
                    print(mode, "verified")
        finally:
            if ids:
                async with open_server(cwd, experimental=True) as server:
                    for tid in reversed(ids):
                        await server.call("thread/archive", threadId=tid)
                        print("archived")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, choices=["identity", "compare", "continuity"])
    asyncio.run(asyncio.wait_for(run(parser.parse_args().run), 300))
