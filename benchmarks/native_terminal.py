"""Live CLI dialogue with a temporary database, synthetic memory and no personal imports."""
import argparse
import asyncio
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from wayne.memory import database
from wayne.native.history import catalog, guard, preview
from wayne.native.session import Session
from wayne.native.terminal import terminal
from wayne.providers.codex_adapter import open_server


async def run():
    with TemporaryDirectory() as folder, patch.object(database, "DATABASE_PATH", Path(folder)/"db"):
        with closing(database.connect_database()) as db:
            database.create_memories_table(db)
            database.save_memory(db, "project", "code", "Mint-473")
            database.save_memory(db, "other", "hidden", "Saffron-998")
        async with open_server(folder, experimental=True) as server:
            session = Session(server, folder, Path(folder)/"registry.json")
            try:
                inputs = ["new", "y", "/memories", "/share 2 deny", "n",
                          "/share 1 Return the project code only.", "y",
                          "What is the code again? Only the code.", "exit"]
                with redirect_stdout(StringIO()), patch("builtins.input", side_effect=inputs):
                    await terminal(session)
                tid = session.chat.thread
                page, _ = await catalog(server)
                guard(tid in page)
                data = await preview(server, tid)
                guard(len(data.messages) == 4 and "Saffron-998" not in data.payload())
                guard(all("Mint-473" in text for role, text in data.messages if role == "assistant"))
                print("verified picker visibility, approved share, declined share and follow-up")
            finally:
                if session.chat:
                    await server.call("thread/archive", threadId=session.chat.thread)
                    print("archived test thread")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    asyncio.run(asyncio.wait_for(run(), 120))
