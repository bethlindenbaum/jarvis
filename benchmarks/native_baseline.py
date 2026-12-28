"""Compare the existing modes against a separate disposable readiness thread."""
import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.session_comparison import run
from wayne.providers import codex_chat
from wayne.providers.codex_adapter import open_server, Conversation
from wayne.native.session import allowance
from wayne.native.history import guard


async def compare():
    with TemporaryDirectory() as folder:
        marker = Path(folder) / "starter"
        async with open_server(folder, experimental=True) as server:
            await allowance(server)
            result = await server.call("thread/start", cwd=folder, sandbox="read-only",
                approvalPolicy="never", ephemeral=False, environments=[], modelProvider="openai",
                developerInstructions=codex_chat.RULES)
            tid = result["thread"]["id"]
            guard(result["thread"]["environments"] == [] and result["sandbox"]["type"] == "readOnly")
            chat = Conversation(server, tid, result["model"])
            await chat.reply(codex_chat.CHECK)
            await codex_chat.check_source(server, tid)
            marker.write_text(tid)
        try:
            with patch.object(codex_chat, "STARTER", marker), (Path(folder)/"results").open("w") as out:
                await run(["intelligence", "efficiency"], out)
        finally:
            async with open_server(folder, experimental=True) as server:
                await server.call("thread/archive", threadId=tid)
                print("temporary starter archived")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    asyncio.run(asyncio.wait_for(compare(), 360))
