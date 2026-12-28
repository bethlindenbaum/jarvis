"""Offline, per-turn routing suggestions. No dispatch or context transfer."""
from dataclasses import dataclass
from enum import Enum
import re
from typing import Mapping

from .eligibility import Eligibility, Reason, Request, evaluate
from .preferences import RoutingPreferences
from .registry import Provider


class Task(Enum):
    SIMPLE = "simple_chat"
    NUANCED = "nuanced_chat"
    TECHNICAL = "technical_reasoning"
    TEACHING = "teaching"
    GENERAL = "general"


@dataclass(frozen=True, slots=True)
class Turn:
    """Metadata from a completed reply, never a predicted or failed turn."""
    provider: str
    task: Task


@dataclass(frozen=True, slots=True)
class Suggestion:
    provider: str | None
    task: Task | None
    reason: str
    eligibility: Eligibility


_RESET = re.compile(r"^(?:new (?:topic|question)|different (?:subject|topic)|switching gears|"
                    r"unrelated(?: question)?|quick detour|never mind)\b[.,:!? -]*")
_SIMPLE = re.compile(r"(?:hi|hello|hey|good (?:morning|evening)|how (?:are you|was your day)|"
                     r"thanks?|thank you|ok(?:ay)?|bye|goodbye|i have (?:a|an) [\w ]*idea)")
_NUANCE = re.compile(r"\b(?:discouraged|frustrated|overwhelmed|anxious|upset|grieving|"
                     r"worried|lonely|struggling|need to vent|don't want advice)\b")
_TEACH = re.compile(r"\b(?:explain|teach|quiz|derive|walk me through|step by step|"
                    r"help me understand|in depth|lesson|proof)\b")
_TECH = re.compile(r"\b(?:debug\w*|code|python|algorithm\w*|processor\w*|cpu|alu|"
                   r"transistor\w*|circuit\w*|robot\w*|voltage\w*|adder|overflow|"
                   r"carry|traceback|compiler|databases?|architecture|refactor|"
                   r"implement|design|diagnose|compare|analyze|tradeoffs?)\b|```")
_FOLLOW = re.compile(r"^(?:why(?: not)?(?=$|[?!.])|how so|what next|and|what about|same|continue|go on|"
                     r"try again|just a hint|still lost|now|wait|actually|i meant|"
                     r"i don't understand|give me more|go deeper|make it|do that)\b|"
                     r"\b(?:that|those|it|its|their|them|earlier|previous|another example)\b")


def _classify(text, previous):
    text = " ".join(text.casefold().replace("’", "'").split())
    text, reset = _RESET.subn("", text)
    text = text.rstrip(".!?")
    if _NUANCE.search(text):
        return Task.NUANCED, False
    if _SIMPLE.fullmatch(text):
        return Task.SIMPLE, False
    if _TEACH.search(text):
        task = Task.TEACHING
    elif _TECH.search(text):
        task = Task.TECHNICAL
    else:
        task = Task.GENERAL
    if previous and not reset and previous.task is not Task.SIMPLE:
        # A casual opener alone is too weak to establish a follow-up topic.
        if task is Task.GENERAL and _FOLLOW.search(text):
            return previous.task, True
        if previous.task in (Task.TECHNICAL, Task.TEACHING):
            if _FOLLOW.search(text) or re.fullmatch(
                    r"(?:more|again|simpler|one more|a hint|[-+]?\d+(?:\.\d+)?(?: [a-z]+)?)", text):
                return previous.task, True
    return task, False


def suggest(text: str, request: Request, providers: Mapping[str, Provider],
            preferences: RoutingPreferences, *, previous: Turn | None = None,
            session_approved=False) -> Suggestion:
    eligible = evaluate(request, providers, preferences, session_approved=session_approved)
    choices = eligible.candidates
    if not choices:
        return Suggestion(None, None, "no eligible provider", eligible)
    task, follow = _classify(text, previous)
    if follow:
        if previous.provider not in choices:
            return Suggestion(None, task, "context handoff required", eligible)
        return Suggestion(previous.provider, task, "continue current topic", eligible)
    if request.override:
        return Suggestion(request.override, task, "manual selection", eligible)

    if task is Task.GENERAL and preferences.priority == "intelligence":
        preferred = preferences.ambiguous_provider
        if preferred in choices:
            return Suggestion(preferred, task, "quality tie-breaker", eligible)
    elif task in (Task.SIMPLE, Task.NUANCED) and preferences.casual_chat != "local_except_nuanced":
        preferred = "ollama" if preferences.casual_chat == "local" else "codex"
    elif task not in (Task.SIMPLE, Task.NUANCED) and (
            preferences.priority in ("privacy", "efficiency") or
            (preferences.priority == "balanced" and task is Task.GENERAL)):
        preferred = "ollama"
    else:
        preferred = next((name for name in ("ollama", "codex")
                          if name in providers and task.value in providers[name].preferred_for),
                         "ollama" if task is Task.SIMPLE else "codex")
    if preferred in choices:
        return Suggestion(preferred, task, "task preference", eligible)

    # Missing authorization is never a reason to request broader access.
    if preferred not in providers or dict(eligible.excluded).get(preferred) is Reason.UNAVAILABLE:
        if preferences.fallback == "wait":
            return Suggestion(None, task, "wait for provider", eligible)
        if preferences.fallback == "ask" or task is not Task.SIMPLE:
            return Suggestion(None, task, "ask before fallback", eligible)
    return Suggestion(next(iter(choices)), task, "only eligible provider", eligible)
