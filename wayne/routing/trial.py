"""Shared provider loop for isolated routing trials and integrated sessions."""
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
from .availability import Cloud
from .conversation import Conversation
from .modes import preferences
from .services import Services
from .topics import cues
from .eligibility import Request, Scope
from .ranking import Task, Turn, suggest
from .registry import snapshot, Status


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


async def run(profile=None, actions=None):
    prefs = preferences(profile)
    private = profile == "private"
    if not private and prefs.cloud_chat not in ("ordinary_only", "ask_session"):
        print("Current cloud preferences do not allow a cloud session.")
        return
    if profile is None:
        print("Separate automatic trial. Use only ordinary, non-sensitive examples. "
              "Any trial message may go to OpenAI with Wayne's persona, names and recent "
              "same-provider trial turns, using your Codex allowance. No saved memories, "
              "tools or original chat. Sharing earlier turns across providers requires approval. /routing off returns.")
    elif private:
        print("Private session. Chat uses verified local Ollama. No Codex connection.")
    else:
        print("Efficiency uses local Ollama for simple chat and favors Codex when uncertain."
              if profile == "efficiency" else "Intelligence prefers Codex for ordinary chat.")
        print(f"{profile.title()} session. Ordinary chat, names, Wayne's persona and recent "
              "authorized turns may go to OpenAI using your Codex allowance. "
              "For sensitive chat, decline and enter /mode private. "
              "Saved facts stay local unless you approve /share. No original chat imported.")
    question = ("Authorize automatic cloud chat for this trial?" if profile is None
                else "Allow cloud chat for this session?")
    if not private and not confirm(question):
        print("Trial cancelled." if profile is None else "Session cancelled.")
        return
    session = Cloud()
    try:
        if not private:
            await session.connect()
        return await dialogue(session, profile, actions)
    except codex_chat.FAILURES:
        print("Session interrupted. No automatic retry.")
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        await session.close()
        print("Trial ended. Original chat preserved." if profile is None else "Session ended.")


_MODES = {"auto": "Auto", "ollama": "Ollama", "codex": "Codex"}


def approve_transfer(source, target, dialogue):
    """Preview the exact role-ordered trial messages, escaping terminal controls."""
    destination = "Codex (OpenAI)" if target == "codex" else "Ollama (local)"
    print(f"This follow-up needs the previous {_MODES[source]} chat. "
          f"Proposed dialogue for {destination} including your new question:")
    for message in dialogue:
        label = "You" if message["role"] == "user" else ASSISTANT_NAME
        print(f"{label}: {json.dumps(message['content'], ensure_ascii=True)}")
    print("These messages may remain in the destination context until "
          "cleared, switched away or trimmed. Another transfer needs fresh approval.")
    return confirm(f"Send this dialogue to {destination}?")


async def dialogue(session, profile=None, actions=None):
    from contextlib import closing
    from wayne.desktop.chat import DesktopChat
    with closing(DesktopChat()) as desktop:
        return await _dialogue(session, profile, actions, desktop)


async def _dialogue(session, profile, actions, desktop):
    prefs = preferences(profile)
    services = Services(actions) if profile else None
    private = profile == "private"
    mode = "ollama" if private else "auto"
    if services:
        print("Use /desktop, /history, /tokens, /memories, /actions, /clear or /mode off. "
              "Falcon proposals and reviews use local Ollama.")
    if not private:
        print("Use /routing ollama, /routing codex or /routing auto. "
              "In auto mode use /ollama or /codex followed by one message. "
              "Check /routing usage or use /routing reconnect to restore Codex.")
    state = Conversation()
    ordinary = Request(scope=Scope.PRIVATE if private else Scope.ORDINARY, cloud_chat_enabled=not private,
                       context=frozenset({"persona", "names", "relevant_authorized_turns"}))
    while True:
        label = f"{profile.title()} · {_MODES[mode]}" if profile else f"{_MODES[mode]} trial"
        try:
            text = input(f"You [{label}]: ").strip()
        except KeyboardInterrupt:
            if services:
                services.choice = None
                print("Input cancelled.")
                continue
            raise
        command = " ".join(text.casefold().split())
        if services and command == "exit":
            return "exit"
        if services and command in ("/provider codex", "/provider ollama"):
            text = "/routing " + command.split()[1]
            command = text
        if command in ("/routing off", "/provider ollama", "exit"):
            return
        if not text:
            continue
        parts = text.split(maxsplit=1)
        verb = parts[0].casefold()
        if services:
            if desktop.handle(text):
                services.choice = None
                continue
            if command == "/mode off":
                return
            if command == "/provider":
                services.choice = None
                latest = state.previous.provider if state.previous else "none"
                model = session.connection.model if session.connection else "disconnected"
                print(f"Mode: {profile}. Routing: {mode}. Last reply: {latest}. "
                      f"Local: {config.MODEL}. Codex: {model}.")
                continue
            if verb == "/mode":
                services.choice = None
                print(f"Current session: {profile}. Use /mode off before changing sessions.")
                continue
            if await services.handle(text, state, session, local_only=private or mode == "ollama"):
                continue
        if verb == "/routing":
            if private:
                print("Private mode is local only. /mode off ends this session.")
                continue
            option = parts[1].casefold() if len(parts) == 2 else "status"
            if option == "reconnect":
                await session.connect()
                continue
            if option == "usage":
                await session.check()
                session.report()
                continue
            if option in _MODES:
                mode = option
            elif option != "status":
                print("Use /routing auto, ollama, codex, status, usage, reconnect or off. Nothing sent.")
                continue
            print(f"Routing: {_MODES[mode]}. No message sent." if services else
                  f"Trial routing: {_MODES[mode]}. No message sent.")
            continue
        override = None if mode == "auto" else mode
        if verb in ("/ollama", "/codex"):
            if override:
                print("Private mode stays local. Nothing sent." if private else
                      "Use /routing auto before a one-message override. Nothing sent.")
                continue
            if len(parts) != 2:
                print(f"Use {verb} followed by a message. Nothing sent.")
                continue
            override = verb[1:]
            text = parts[1]
        previous, history, paused = state.previous, state.history, state.paused
        back = verb == "/back"
        if back:
            if len(parts) != 2 or not paused:
                print("Use /back followed by a question during a short detour. Nothing sent.")
                continue
            text = parts[1]
        if command == "/clear":
            state = Conversation()
            print("Trial cleared." if not services else "Session cleared.")
            continue
        if len(text) > max(config.CODEX_DIALOGUE_BYTES, config.INPUT_BUDGET):
            print("Message too long. Nothing sent.")
            continue
        excluded = (text.startswith("/") or read_request(text) is not None) if private else outside_trial(text)
        if excluded:
            if services:
                print("Outside ordinary chat. Nothing sent. Use /mode off to return.")
            else:
                print("Outside ordinary trial chat. Nothing sent. Use /routing off to return.")
            continue
        reset, aside, returning = cues(text, paused)
        resume = back or returning
        routing_previous = None if resume or aside or reset else previous
        if resume:
            original, saved, _ = paused
            if override and override != original.provider:
                print(f"Paused topic belongs to {_MODES[original.provider]}. Nothing sent.")
                continue
            override = original.provider
        providers = dict(snapshot(connection=session.connection, paused=session.connection is None))
        labels = replace(ordinary, override=override)
        decision = suggest(text, labels, providers, prefs,
                           previous=routing_previous, session_approved=True)
        cloud_candidate = ("codex" in (decision.provider, override)
                           or decision.reason == "ask before fallback")
        if cloud_candidate and "codex" in decision.eligibility.candidates:
            await session.check()
            if session.blocked or not session.connection:
                session.report()
                providers["codex"] = replace(providers["codex"], status=Status.PAUSED)
                decision = suggest(text, labels, providers, prefs,
                                   previous=routing_previous, session_approved=True)
            elif (session.remaining is not None and session.remaining <= 10
                  and prefs.usage == "adaptive"):
                session.report()
                if not confirm("Low allowance. Use Codex for this message?"):
                    print("Nothing sent. Use /routing ollama to select local processing.")
                    continue
        name = decision.provider
        if decision.reason == "ask before fallback" and not override:
            alternate = next(iter(decision.eligibility.candidates))
            if not confirm(f"Preferred provider unavailable. Use {_MODES[alternate]} for this question?"):
                print("Nothing sent.")
                continue
            name = alternate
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
        detour = (not resume and not transfer and previous is not None and
                  (aside or
                   (switched and decision.task is Task.SIMPLE and not reset)))
        prior = [] if switched or detour or reset else history
        if resume:
            prior = saved
        if transfer:
            prior = state.topic()
            if not prior:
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
        if resume and len(request) != len(saved) + (1 if cloud else 2):
            print("Paused topic cannot fit in full. Nothing sent. Restate the question.")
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
        notice = " Approved context." if transfer else " New context." if switched or detour or reset else ""
        if resume:
            route, notice = "Resume", " Original topic only."
        print(f"[{route}: {_MODES[name]}]" + notice)
        try:
            if cloud:
                reply = await codex_chat.interruptible(session.connection, request)
            else:
                reply = brain.OllamaProvider(local_only=True, timeout=120).generate(
                    request, model=config.MODEL, context_size=config.CONTEXT_SIZE,
                    max_tokens=config.REPLY_RESERVE, structured=False, benchmark=False)
        except (KeyboardInterrupt, *codex_chat.FAILURES) as error:
            if cloud:
                await session.pause(error)
            else:
                print("Ollama unavailable. Check the local model.")
            print("Previous context kept. Failed message not replayed.")
            continue
        state.commit(Turn(name, decision.task), request if cloud else request[1:], reply,
                     reset=reset, detour=detour, transfer=transfer, resume=resume,
                     follow=decision.reason == "continue current topic")
        if detour and state.paused:
            print("Topic paused. Use /back <question> within two detour exchanges.")
        print(f"{ASSISTANT_NAME}: {reply.text}")
        if reply.truncated:
            print("Reply reached the token limit.")
