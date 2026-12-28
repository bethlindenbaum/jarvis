"""Read only this running Codex conversation. Output counts, never contents."""
import asyncio
import os
from tempfile import TemporaryDirectory
from wayne.native.history import preview, guard
from wayne.providers.codex_adapter import open_server


async def check():
    tid = os.environ["CODEX_THREAD_ID"]
    with TemporaryDirectory() as folder:
        async with open_server(folder, experimental=True) as server:
            data = await preview(server, tid)
            guard(data.tid == tid and data.messages)
            print("Verified selected thread. Messages:", len(data.messages),
                  "characters:", sum(len(t) for _, t in data.messages), "busy:", data.busy)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    asyncio.run(asyncio.wait_for(check(), 45))
