"""Replay processor questions in disposable threads. Only aggregate timings are printed."""
import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from wayne.native.session import Session, allowance
from wayne.native.history import guard
from wayne.providers.codex_adapter import open_server

PROMPTS = ["hello", "I have a potentially terrible idea", "I want to build my own processor",
           "What would you recommend I do first?", "Can you explain that in much greater technical detail?"]


async def study(mode):
    with TemporaryDirectory() as cwd:
        async with open_server(cwd, experimental=True) as server:
            session = Session(server, cwd, Path(cwd)/"test.json")
            await session.open()
            tid = session.chat.thread
            try:
                for i, prompt in enumerate(PROMPTS):
                    start = monotonic()
                    if mode == "probe":
                        await allowance(server)
                        answer = (await session.chat.reply(prompt, timeout=600)).text
                    else:
                        chunks = []
                        def capture(chunk):
                            chunks.append(chunk)
                            if len(chunks) == 1 or len(chunks) % 2000 == 0:
                                print("stream", i, len(chunks), round(monotonic()-start, 2), flush=True)
                        session.emit = capture
                        answer = await session.send(prompt)
                        joined = "".join(chunks).strip()
                        if joined != answer:
                            print("lengths", len(joined), len(answer), "same words", joined.split() == answer.split())
                        guard(joined == answer)
                        print("chunks", len(chunks), flush=True)
                    print(i, "first", session.chat.first_text_s, "total", round(monotonic()-start,2),
                          "chars", len(answer), flush=True)
                guard(len(answer) > 500)
                print("adder mentioned", "adder" in answer.lower())
            finally:
                await server.call("thread/archive", threadId=tid)
                print("archived")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, choices=["probe", "stream"])
    asyncio.run(study(parser.parse_args().run))
