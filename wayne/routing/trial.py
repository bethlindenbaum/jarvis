"""Opt-in ordinary text trial. No normal chat, tools, memories or handoffs."""
import re

import config
from personality import ASSISTANT_NAME, SYSTEM_PROMPT
from wayne import brain
from wayne.actions.requests import read_request
from wayne.memory.local_recall import confirm
from wayne.providers import codex_chat
from .eligibility import Request, Scope
from .ranking import Turn, suggest
from .registry import snapshot


# A backstop for obvious out-of-scope input, never a source of cloud consent.
_RESTRICTED = re.compile(
    r"\b(?:private|confidential|secret|password|credentials?|api[ _-]?key|"
    r"local[ -]only|offline|do not send|don.t send|stay local|"
    r"memories|my favou?rite|my project|remember this|screenshot)\b|"
    r"\b(?:read|open|delete|edit|run|write)\b.*\b(?:file|window|script|command|folder)\b|"
    r"sk-[\w-]{12,}|/Users/|```", re.I)


def local_request(history, text):
    system = dict(role="system", content=SYSTEM_PROMPT)
    latest = dict(role="user", content=text)
    remaining = config.INPUT_BUDGET - sum(
        brain.input_bound(item["content"]) for item in (system, latest))
    if remaining < 0:
        return None
    start = len(history)
    while start:
        remaining -= sum(brain.input_bound(item["content"]) for item in history[start-2:start])
        if remaining < 0:
            break
        start -= 2
    return [system, *history[start:], latest]


async def run():
    if config.ROUTING.cloud_chat not in ("ordinary_only", "ask_session"):
        print("Current cloud preferences do not allow a session trial.")
        return
    print("Separate automatic trial. Use only ordinary, non-sensitive examples. "
          "Any trial message may go to OpenAI with Wayne's persona, names and recent "
          "same-provider trial turns, using your Codex allowance. No saved memories, "
          "tools or original chat. Switching starts fresh. /routing off returns.")
    if not confirm("Authorize automatic cloud chat for this trial?"):
        print("Trial cancelled.")
        return
    connection = None
    try:
        connection = codex_chat.Connection(codex_chat.STARTER.read_text().strip())
        await connection.connect()
        await dialogue(connection)
    except codex_chat.FAILURES:
        print("Trial unavailable or interrupted. No automatic retry.")
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        if connection:
            await connection.close()
        print("Trial ended. Original chat preserved.")


async def dialogue(connection):
    previous = None
    history = []
    ordinary = Request(scope=Scope.ORDINARY, cloud_chat_enabled=True,
                       context=frozenset({"persona", "names", "relevant_authorized_turns"}))
    while True:
        text = input("You [Auto trial]: ").strip()
        command = " ".join(text.casefold().split())
        if command in ("/routing off", "/provider ollama", "exit"):
            return
        if not text:
            continue
        if command == "/clear":
            previous, history = None, []
            print("Trial cleared.")
            continue
        if text.startswith("/") or _RESTRICTED.search(text) or read_request(text) is not None:
            print("Outside ordinary trial chat. Nothing sent. Use /routing off to return.")
            continue
        decision = suggest(text, ordinary, snapshot(connection=connection), config.ROUTING,
                           previous=previous, session_approved=True)
        name = decision.provider
        if not name:
            print("No eligible route for this turn. Nothing sent. Use /routing off to return.")
            continue
        switched = previous is not None and previous.provider != name
        prior = [] if switched else history
        cloud = name == "codex"
        request = (codex_chat.bounded_request(prior, text, None) if cloud
                   else local_request(prior, text))
        if not request or (decision.reason == "continue current topic" and len(request) <= (1 if cloud else 2)):
            print("Insufficient context space. Nothing sent. Shorten the message or use /clear.")
            continue
        label = "Codex" if cloud else "Ollama"
        print(f"[Auto: {label}]" + (" New context." if switched else ""))
        if cloud:
            reply = await codex_chat.interruptible(connection, request)
        else:
            reply = brain.OllamaProvider(local_only=True).generate(
                request, model=config.MODEL, context_size=config.CONTEXT_SIZE,
                max_tokens=config.REPLY_RESERVE, structured=False, benchmark=False)
        retained = request if cloud else request[1:]
        history = retained + [dict(role="assistant", content=reply.text)]
        previous = Turn(name, decision.task)
        print(f"{ASSISTANT_NAME}: {reply.text}")
        if reply.truncated:
            print("Reply reached the token limit.")
