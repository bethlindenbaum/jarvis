"""Opt-in text chat. Only the fixed starter can ever be resumed."""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import config
import handoff
from brain import ModelError, Reply
from codex_adapter import open_server
from local_recall import approved_request, handle_local
from memory import show_context, show_history, show_tokens
from personality import ASSISTANT_NAME, USER_NAME, PERSONALITY, COMMUNICATION

STARTER = Path(__file__).resolve().parent / "data" / "codex-starter-id"
CHECK = "Wayne text-only readiness check. Reply only READY."
RULES = PERSONALITY + "\n" + COMMUNICATION + """
Answer the last user message in the supplied dialogue as the assistant.
This is text-only chat. No local memories, tools, files, or actions are available.
Never claim to have accessed or changed anything. Admit uncertainty."""


def verify(thread, tid):
    turns = thread["turns"]
    if (thread["id"] != tid or thread["environments"] != [] or len(turns) != 1
            or turns[0]["status"] != "completed"):
        raise ModelError("Starter thread is not isolated.")
    items = turns[0]["items"]
    if ([i["type"] for i in items] != ["userMessage", "agentMessage"]
            or len(items[0]["content"]) != 1 or items[0]["content"][0]["text"] != CHECK
            or items[1]["text"].strip() != "READY"):
        raise ModelError("Unexpected starter content.")
    return turns[0]["id"]


async def check_source(server, tid):
    result = await server.call("thread/read", threadId=tid, includeTurns=True)
    return verify(result["thread"], tid)


async def prepare(server, tid, cwd):
    result = await server.call("thread/resume", threadId=tid, cwd=cwd,
                               sandbox="read-only", approvalPolicy="never",
                               modelProvider="openai", developerInstructions=RULES)
    if (result["thread"]["id"] != tid or result["sandbox"]["type"] != "readOnly"
            or result["sandbox"]["networkAccess"] is not False
            or result["modelProvider"] != "openai" or result["approvalPolicy"] != "never"):
        raise ModelError("Unexpected Codex permissions.")
    # Resume can restore the default local environment. Clear it before any prompt.
    await server.call("thread/settings/update", threadId=tid, environments=[])
    return await check_source(server, tid), result["model"]


async def sample(server, tid, turn, dialogue):
    if await check_source(server, tid) != turn:
        raise ModelError("Starter changed.")
    # Never submit user text as a tool-capable turn or inject it into saved history.
    prompt = (f"Configured names: user = {USER_NAME}, assistant = {ASSISTANT_NAME}. "
              "Reply as the assistant to the last user message in this dialogue.\n"
              + json.dumps(dialogue, ensure_ascii=False))
    result = await server.call("thread/sample", threadId=tid, expectedTurnId=turn,
                               disableMcp=True, prompt=prompt)
    if result["sourceTurnId"] != turn or await check_source(server, tid) != turn:
        raise ModelError("Unexpected Codex source.")
    text = result.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ModelError("No text returned. Tool requests are unsupported.")
    return Reply(text.strip(), (result.get("inputTokens"), result.get("outputTokens")), False)


async def chat():
    """Return keep, local or exit. Never receive the local conversation."""
    if not STARTER.is_file():
        print("Codex unavailable. No approved starter thread configured.")
        return "keep"
    print("Codex sends Wayne's persona, names and this new chat to OpenAI using your "
          "Codex allowance. Switching clears the current chat. Local context stays private unless you approve /share or /resume.")
    if input("Switch to Codex? [y/N] ").strip().lower() not in ("y", "yes"):
        return "keep"
    active = False
    try:
        tid = STARTER.read_text().strip()
        with TemporaryDirectory() as cwd:
            async with open_server(cwd, experimental=True) as server:
                async with asyncio.timeout(30):
                    turn, model = await prepare(server, tid, cwd)
                active = True
                print(f"Codex ({model}) · fresh text-only chat. /provider ollama to return.")
                return await dialogue_loop(server, tid, turn, model)
    except ModelError as error:
        print(f"Codex unavailable. {error}")
    except TimeoutError:
        print("Codex timed out during " + ("chat." if active else "startup."))
    except OSError:
        print("Could not access the Codex starter file or app server.")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        print("Unexpected Codex response. Could not verify isolation.")
    if not active:
        print("Still on Ollama. Current chat preserved.")
    return "local" if active else "keep"


def bounded_request(history, text, note):
    """Keep the newest contiguous complete exchanges and the entire new question."""
    prefix = [dict(role="user", content=handoff.background(note))] if note else []
    latest = dict(role="user", content=text)
    request = prefix + [latest]
    def size(items):
        return len(json.dumps(items, ensure_ascii=False).encode())
    if size(request) > config.CODEX_DIALOGUE_BYTES:
        return None
    recent = []
    for end in range(len(history), max(0, len(history) - 2 * config.CODEX_HISTORY_PAIRS), -2):
        pair = history[end - 2:end]
        candidate = prefix + pair + recent + [latest]
        if size(candidate) > config.CODEX_DIALOGUE_BYTES:
            break
        recent = pair + recent
        request = candidate
    return request


async def dialogue_loop(server, tid, turn, model):
    history = []
    note = None
    context = usage = None
    while True:
        text = input("You [Codex]: ").strip()
        command = " ".join(text.casefold().split())
        if not text:
            continue
        if command == "exit":
            return "exit"
        if command == "/provider ollama":
            return "local"
        if command in ("/provider", "/provider codex"):
            print(f"Codex ({model}) · text only")
        elif command == "/clear":
            history.clear()
            note = None
            context = usage = None
            print("Conversation cleared.")
        elif command.split()[0] == "/handoff":
            handoff.save_note(text, history)
        elif command == "/resume":
            note = handoff.resume_note(cloud=True) or note
        elif command == "/history":
            show_history(history)
        elif command == "/context":
            show_context(context)
        elif command == "/tokens":
            show_tokens(usage)
        else:
            one_time = command.split()[0] == "/share"
            if one_time:
                request = approved_request(text)
                if not request:
                    continue
            elif text.startswith("/") and command not in ("/memory", "/memories"):
                print("Use /memories, /share ID question or /provider ollama. No message sent.")
                continue
            elif handle_local(text):
                continue
            else:
                request = bounded_request(history, text, note)
            if not request or len(json.dumps(request, ensure_ascii=False).encode()) > config.CODEX_DIALOGUE_BYTES:
                print("Message too long. Please split it into smaller parts. Nothing sent.")
                continue
            async with asyncio.timeout(120):
                reply = await sample(server, tid, turn, request)
            context, usage = request, reply.usage
            if not one_time:
                retained = request[1:] if note else request
                if len(retained) - 1 < len(history):
                    print("Older exchanges omitted from Codex context.")
                history = retained + [dict(role="assistant", content=reply.text)]
            print(f"{ASSISTANT_NAME}: {reply.text}")
