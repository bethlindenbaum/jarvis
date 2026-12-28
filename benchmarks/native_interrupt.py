"""Exercise real SIGINT and restart using one disposable board discussion."""
import argparse
import asyncio
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import signal
from tempfile import TemporaryDirectory

from wayne.native.display import respond
from wayne.native.history import guard, preview
from wayne.native.session import Session
from wayne.providers.codex_adapter import open_server


async def stop(chat):
    while not chat.active:
        await asyncio.sleep(.01)
    while not output.getvalue():
        await asyncio.sleep(.01)
    signal.raise_signal(signal.SIGINT)


async def study(folder):
    registry = Path(folder)/"study.json"
    async with open_server(folder, experimental=True, isolate_signals=True) as server:
        session = Session(server, folder, registry)
        await session.open()
        tid = session.chat.thread
        try:
            await session.send("The project is Fern-58. Answer OK.")
            checkpoint = registry.read_text()
            for n in range(2):
                output.seek(0)
                output.truncate()
                with redirect_stdout(output):
                    task = asyncio.create_task(stop(session.chat))
                    try:
                        timing = await respond(session, "Write 40 paragraphs about ripple carry adder design.")
                    finally:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                print(timing, "partial chars", len(output.getvalue()))
                guard("Stopped by request" in timing)
                if n == 0:
                    guard("Fern-58" in await session.send("What is the project name? Name only."))
                    print("same session recall verified")
                    checkpoint = registry.read_text()
            registry.write_text(checkpoint)
        except BaseException:
            await server.call("thread/archive", threadId=tid)
            raise
    async with open_server(folder, experimental=True, isolate_signals=True) as server:
        try:
            session = Session(server, folder, registry)
            session.load()
            data = await preview(server, tid)
            guard(data.interrupted_after == session.saved[tid])
            await session.recover(tid, data.head)
            await session.open("resume", tid)
            for i in range(5):
                chunks = []
                session.emit = chunks.append
                answer = await session.send(f"What is the project name? Follow it with the number {i}.")
                guard("Fern-58" in answer and str(i) in answer and "".join(chunks).strip() == answer)
                print("verified follow-up", i)
        finally:
            await server.call("thread/archive", threadId=tid)
            print("archived")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    output = StringIO()
    with TemporaryDirectory() as folder:
        asyncio.run(asyncio.wait_for(study(folder), 180))
