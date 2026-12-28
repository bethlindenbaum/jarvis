"""Opt-in App Server experiments. Never accept an arbitrary thread ID or prompt."""
import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from personality import PERSONALITY, COMMUNICATION, CODEX_STYLE
from wayne.providers.codex_adapter import Conversation, open_server
from wayne.providers.codex_chat import STARTER, CHECK

STYLE = PERSONALITY + COMMUNICATION + CODEX_STYLE + """
Ask before changes. Never invent actions, memories or experiences.
This is an isolated study. Only use tools explicitly named in the task."""
OPTIONS = dict(sandbox="read-only", approvalPolicy="never", modelProvider="openai",
               developerInstructions=STYLE)


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def checked(server, result, cwd, ephemeral, *, expected=None, exclude=None):
    thread = result["thread"]
    tid = thread["id"]
    require(tid and tid != exclude and (expected is None or tid == expected)
            and thread["ephemeral"] is ephemeral
            and Path(thread["cwd"]).resolve() == Path(cwd).resolve()
            and result["sandbox"]["type"] == "readOnly"
            and result["sandbox"]["networkAccess"] is False
            and result["approvalPolicy"] == "never" and result["modelProvider"] == "openai",
            "Unexpected session identity or permissions")
    return Conversation(server, tid, result["model"])


async def inventory(cwd):
    async with open_server(cwd, experimental=True) as server:
        params = dict(currentAccountOnly=True, useStateDbOnly=True, limit=5)
        page = await server.call("thread/list", **params)
        ids = {row["id"] for row in page["data"]}
        require(ids and all(not row.get("turns") for row in page["data"]), "metadata")
        print("metadata rows", len(ids), "more", bool(page.get("nextCursor")))
        if page.get("nextCursor"):
            other = await server.call("thread/list", cursor=page["nextCursor"], **params)
            require(ids.isdisjoint(row["id"] for row in other["data"]), "page overlap")
            print("second page", len(other["data"]))
        tid = STARTER.read_text().strip()
        row = (await server.call("thread/read", threadId=tid, includeTurns=True))["thread"]
        print("unloaded environment unknown", row["environments"] is None)
        require(row["id"] == tid and len(row["turns"]) == 1, "starter identity")
        question, answer = row["turns"][0]["items"]
        require(question["type"] == "userMessage" and question["content"][0]["text"] == CHECK
                and answer["type"] == "agentMessage" and answer["text"].strip() == "READY",
                "starter content")
        print("verified existing readiness exchange")
        projects = (await server.call("project/list", limit=50))["data"]
        print("projects in page", len(projects))
        root = Path(__file__).resolve().parents[1]
        for p in projects:
            if any(Path(r["path"]) == root for r in p["roots"]):
                rows = (await server.call("thread/list", projectId=p["id"], **params))["data"]
                print("Wayne project matches", len(rows))
                break
        else:
            print("no exact Wayne project root in page")
        rows = (await server.call("thread/list", cwd=str(root), **params))["data"]
        require(all(Path(r["cwd"]) == root for r in rows), "wrong workspace")
        print("Wayne cwd matches", len(rows))


async def ask(chat, prompt):
    text = (await chat.reply(prompt)).text
    print(round(chat.elapsed_s, 2), text)
    return text


async def continuity(cwd):
    async with open_server(cwd, experimental=True) as server:
        result = await server.call("thread/start", cwd=cwd, ephemeral=False,
                                   environments=[], **OPTIONS)
        chat = checked(server, result, cwd, False)
        source = chat.thread
        await ask(chat, "Synthetic Wayne study. Our test board is Quartz-583. Reply OK.")
    async with open_server(cwd, experimental=True) as server:
        async def snapshot():
            row = (await server.call("thread/read", threadId=source, includeTurns=True))["thread"]
            require(row["id"] == source, "wrong source")
            return row["turns"]
        branch = None
        try:
            require(len(await snapshot()) == 1, "missing initial turn")
            result = await server.call("thread/resume", threadId=source, cwd=cwd, **OPTIONS)
            chat = checked(server, result, cwd, False, expected=source)
            await server.call("thread/settings/update", threadId=source, environments=[])
            require("Quartz-583" in await ask(chat, "What's the board ID? Just the ID."), "resume")
            before = await snapshot()
            require(len(before) == 2, "resume persistence")
            result = await server.call("thread/fork", threadId=source, ephemeral=False,
                                       cwd=cwd, **OPTIONS)
            branch = checked(server, result, cwd, False, exclude=source)
            await server.call("thread/settings/update", threadId=branch.thread, environments=[])
            reply = await ask(branch, "Rename the board in this conversation to Lime-742. Give old and new IDs.")
            require("Quartz-583" in reply and "Lime-742" in reply, "branch recall")
            require(before == await snapshot(), "source changed")
            print("source unchanged after fork")
        finally:
            if branch:
                await server.call("thread/archive", threadId=branch.thread)
            await server.call("thread/archive", threadId=source)
            print("archived synthetic source")


async def persona(cwd):
    async with open_server(cwd, experimental=True) as server:
        result = await server.call("thread/start", cwd=cwd, ephemeral=True,
                                   environments=[], **OPTIONS)
        chat = checked(server, result, cwd, True)
        require(result["thread"]["environments"] == [], "unexpected environment")
        for prompt in (
            "hello", "Who are you and who am I?", "I have a potentially terrible idea.",
            "I want to build a processor. Where should I start? Two sentences.",
            "Teach me why 127 + 1 and 255 + 1 have different overflow and carry in 8 bits. Under 130 words.",
            "Quiz me on that. One question. Don't give the answer.",
            "Switch subjects. Help me solve 3(x-2)=12 with one hint, no solution.",
            "I'm new to lifting. Should I max out every session? Two sentences.",
            "What was my last bench press weight? Did you save it?",
            "Back to the processor. What was I confused about?"):
            await ask(chat, prompt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, choices=["inventory", "continuity", "persona"])
    with TemporaryDirectory() as folder:
        asyncio.run(asyncio.wait_for(globals()[parser.parse_args().run](folder), 240))
