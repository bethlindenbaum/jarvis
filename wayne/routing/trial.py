"""Opt-in ordinary text trial. No normal chat, tools, memories or saved handoffs."""
from dataclasses import replace
import json
import re
import unicodedata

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
    r"local[ -]only|offline|(?:do not|don.t|never) (?:send|share|upload)|"
    r"stay local|keep (?:this|it) local|no cloud|"
    r"memories|my favou?rite|my project|remember this|screenshot)\b|"
    r"\b(?:read|open|delete|edit|run|write)\b.*\b(?:file|window|script|command|folder)\b|"
    r"sk-[\w-]{12,}|/Users/|```", re.I)


def outside_trial(text):
    # Normalize only for screening. Never rewrite the actual model input.
    normalized = unicodedata.normalize("NFKC", text)
    screened = " ".join(normalized.split())
    return (screened.startswith("/") or any(unicodedata.category(c) in {"Cf", "Cs"}
                                          for c in normalized)
            or _RESTRICTED.search(screened) is not None
            or read_request(screened) is not None)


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
          "tools or original chat. Sharing earlier turns across providers requires approval. /routing off returns.")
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


_MODES = {"auto": "Auto", "ollama": "Ollama", "codex": "Codex"}


def approve_transfer(source, target, dialogue):
    """Preview the exact role-ordered trial messages, escaping terminal controls."""
    destination = "Codex (OpenAI)" if target == "codex" else "Ollama (local)"
    print(f"This follow-up needs the previous {_MODES[source]} chat. "
          f"Proposed dialogue for {destination} including your new question:")
    for message in dialogue:
        label = "You" if message["role"] == "user" else ASSISTANT_NAME
        print(f"{label}: {json.dumps(message['content'], ensure_ascii=True)}")
    print("These messages may remain in the destination's trial context until "
          "cleared, switched away or trimmed. Another transfer needs fresh approval.")
    return confirm(f"Send this dialogue to {destination}?")


async def dialogue(connection):
    mode = "auto"
    print("Use /routing ollama, /routing codex or /routing auto. "
          "In auto mode use /ollama or /codex followed by one message.")
    previous = None
    history = []
    topic_pairs = 0
    ordinary = Request(scope=Scope.ORDINARY, cloud_chat_enabled=True,
                       context=frozenset({"persona", "names", "relevant_authorized_turns"}))
    while True:
        text = input(f"You [{_MODES[mode]} trial]: ").strip()
        command = " ".join(text.casefold().split())
        if command in ("/routing off", "/provider ollama", "exit"):
            return
        if not text:
            continue
        parts = text.split(maxsplit=1)
        verb = parts[0].casefold()
        if verb == "/routing":
            option = parts[1].casefold() if len(parts) == 2 else "status"
            if option in _MODES:
                mode = option
            elif option != "status":
                print("Use /routing auto, ollama, codex, status or off. Nothing sent.")
                continue
            print(f"Trial routing: {_MODES[mode]}. No message sent.")
            continue
        override = None if mode == "auto" else mode
        if verb in ("/ollama", "/codex"):
            if override:
                print("Use /routing auto before a one-message override. Nothing sent.")
                continue
            if len(parts) != 2:
                print(f"Use {verb} followed by a message. Nothing sent.")
                continue
            override = verb[1:]
            text = parts[1]
        if command == "/clear":
            previous, history, topic_pairs = None, [], 0
            print("Trial cleared.")
            continue
        if len(text) > max(config.CODEX_DIALOGUE_BYTES, config.INPUT_BUDGET):
            print("Message too long. Nothing sent.")
            continue
        if outside_trial(text):
            print("Outside ordinary trial chat. Nothing sent. Use /routing off to return.")
            continue
        decision = suggest(text, replace(ordinary, override=override),
                           snapshot(connection=connection), config.ROUTING,
                           previous=previous, session_approved=True)
        name = decision.provider
        # A preference or a provider outage alone never authorizes a transfer.
        transfer = (decision.reason == "context handoff required"
                    and override in decision.eligibility.candidates)
        if transfer:
            name = override
        if not name:
            if decision.reason == "context handoff required":
                print(f"This follow-up needs the previous {_MODES[previous.provider]} chat. "
                      "Nothing sent. Use that provider or restate the question independently.")
            elif override:
                print(f"{_MODES[override]} is unavailable or ineligible. Nothing sent.")
            else:
                print("No eligible route for this turn. Nothing sent. Use /routing off to return.")
            continue
        switched = previous is not None and previous.provider != name
        prior = [] if switched else history
        if transfer:
            prior = history[-2 * topic_pairs:]
            if len(prior) != 2 * topic_pairs or not prior:
                print("Earlier turns no longer fit. Nothing sent. Restate the question independently.")
                continue
            if any(outside_trial(item["content"]) for item in prior):
                print("Earlier content is outside trial sharing rules. Nothing sent.")
                continue
        cloud = name == "codex"
        request = (codex_chat.bounded_request(prior, text, None) if cloud
                   else local_request(prior, text))
        if not request or (decision.reason == "continue current topic" and len(request) <= (1 if cloud else 2)):
            print("Insufficient context space. Nothing sent. Shorten the message or use /clear.")
            continue
        if transfer:
            dialogue_items = request if cloud else request[1:]
            if len(dialogue_items) != len(prior) + 1:
                print("The full topic cannot fit. Nothing sent. Restate the question independently.")
                continue
            if not approve_transfer(previous.provider, name, dialogue_items):
                print("Transfer cancelled. Nothing sent. Previous context unchanged.")
                continue
        route = "Auto" if not override else ("Once" if mode == "auto" else "Manual")
        notice = " Approved context." if transfer else " New context." if switched else ""
        print(f"[{route}: {_MODES[name]}]" + notice)
        if cloud:
            reply = await codex_chat.interruptible(connection, request)
        else:
            reply = brain.OllamaProvider(local_only=True).generate(
                request, model=config.MODEL, context_size=config.CONTEXT_SIZE,
                max_tokens=config.REPLY_RESERVE, structured=False, benchmark=False)
        retained = request if cloud else request[1:]
        history = retained + [dict(role="assistant", content=reply.text)]
        if transfer or decision.reason == "continue current topic":
            topic_pairs += 1
        else:
            topic_pairs = 1
        previous = Turn(name, decision.task)
        print(f"{ASSISTANT_NAME}: {reply.text}")
        if reply.truncated:
            print("Reply reached the token limit.")
