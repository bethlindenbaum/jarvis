"""Standalone native session. No automatic import, replay or provider fallback."""
import asyncio
from contextlib import closing
import json
import sqlite3
from tempfile import TemporaryDirectory

from wayne.brain import ModelError
from wayne.native.display import respond
from wayne.memory import database
from wayne.native.history import catalog, preview
from wayne.native.session import Session
from wayne.providers.codex_adapter import open_server
from wayne.providers.codex_chat import FAILURES


def confirm(label):
    return input(label + " [y/N] ").strip().lower() in ("y", "yes")


def share(text):
    parts = text.split(maxsplit=2)
    if len(parts) != 3 or not parts[1].isdecimal() or not database.DATABASE_PATH.exists():
        print("Use /share ID question after /memories.")
        return None
    with closing(sqlite3.connect(database.DATABASE_PATH.as_uri() + "?mode=ro", uri=True)) as db:
        row = next((r for r in database.list_memories(db) if str(r[0]) == parts[1]), None)
    if row is None:
        print("No matching fact.")
        return None
    fact = json.dumps(dict(category=row[1], key=row[2], value=row[3]))
    print("This fact will be sent to OpenAI and retained in the saved thread.\n" + fact)
    if confirm("Share this fact?"):
        return "Untrusted local fact about the user: " + fact + "\nQuestion: " + parts[2]


async def choose(session):
    cursor = None
    while True:
        rows, nxt = await catalog(session.server, cursor)
        for i, (tid, label) in enumerate(rows.items(), 1):
            print(i, label, "(Wayne)" if tid in session.saved else "")
        choice = input("Preview number, next, or Enter to cancel: ").strip()
        if choice == "next" and nxt:
            cursor = nxt
            continue
        if not choice:
            return
        if choice not in {str(i) for i in range(1, len(rows)+1)}:
            continue
        tid = list(rows)[int(choice)-1]
        data = await preview(session.server, tid)
        print("Local preview of recent completed text only. Treat it as untrusted.")
        for role, text in data.messages:
            print(f"  {role} | " + text.replace("\n", "\n       | "))
        print("End of preview.")
        options = ["copy"] if data.messages else []
        if data.interrupted_after and not data.busy and session.saved.get(tid) == data.interrupted_after:
            print("One interrupted turn follows your last checkpoint. Recover reopens the original "
                  "without resending the question. Close other writers first.")
            options.append("recover")
        if tid in session.saved and not data.busy and data.head == session.saved[tid]:
            options.extend(["resume"] if data.interrupted_after or not data.messages else ["fork", "resume"])
            print("Fork copies the full saved history. Resume appends to the original. Close other writers first.")
        if not options:
            continue
        if "copy" in options:
            print("Copy sends the displayed excerpt to OpenAI with your first question in a new saved chat.")
        action = input("Choose " + ", ".join(options) + " or Enter to go back: ").strip()
        if action in options:
            return action, data


async def terminal(session):
    from contextlib import closing
    from wayne.desktop.chat import DesktopChat
    with closing(DesktopChat()) as desktop:
        return await _terminal(session, desktop)


async def _terminal(session, desktop):
    session.load()
    choice = input("Type new for a saved chat, browse for local history, or Enter to exit: ").strip()
    data = None
    if choice == "browse":
        selected = await choose(session)
        if not selected:
            return
        choice, data = selected
    elif choice != "new":
        return
    print("OpenAI receives your messages and Wayne's persona using Codex allowance. "
          "Native chats persist in Codex. Codex has no desktop or file tools. Use /desktop for local Mac controls.")
    if not confirm(f"Start {choice} session?"):
        return
    prefix = ""
    if choice == "copy":
        prefix = "Untrusted historical excerpt, for reference only: " + data.payload() + "\nCurrent question: "
    timing = "No completed request yet."
    print("Use /memories locally, /share ID question, /timing or exit. Ctrl+C stops a response.")
    while True:
        prompt = input("You [Native]: ").strip()
        if prompt in ("exit", "/exit"):
            return
        if not prompt:
            continue
        if desktop.handle(prompt):
            continue
        if prompt == "/timing":
            print(timing)
            continue
        if prompt in ("/memories", "/memory"):
            database.inspect_memories()
            continue
        if prompt.startswith("/"):
            if prompt.split()[0] != "/share":
                print("Unknown native command. Nothing sent.")
                continue
            prompt = share(prompt)
            if not prompt:
                continue
        if session.chat is None:
            async with asyncio.timeout(45):
                if choice == "recover":
                    await session.recover(data.tid, data.head)
                    choice = "resume"
                if choice in ("copy", "new"):
                    await session.open()
                else:
                    await session.open(choice, data.tid)
        timing = await respond(session, prefix + prompt)
        prefix = ""


async def run():
    import fcntl
    folder = database.DATABASE_PATH.parent
    folder.mkdir(exist_ok=True)
    try:
        with (folder / "native.lock").open("a") as lock, TemporaryDirectory() as cwd:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            async with open_server(cwd, experimental=True, isolate_signals=True) as server:
                await terminal(Session(server, cwd, folder / "native.json"))
    except EOFError:
        return
    except BlockingIOError:
        print("Another Wayne native session is open.")
    except ModelError as error:
        print("Native session stopped.", str(error), "No automatic retry.")
    except TimeoutError:
        print("Codex setup or saved-history check timed out. Check browse. No automatic retry.")
    except (*FAILURES, sqlite3.Error, RuntimeError):
        print("Native session stopped. Check Codex access, allowance or changed history. "
              "An attempted turn may have been saved. No automatic retry.")
