"""Metadata-only candidate filtering. No prompt inspection, transfer or dispatch."""
from dataclasses import dataclass
from enum import Enum
from typing import Mapping

from .preferences import RoutingPreferences
from .registry import Provider, Status


class Scope(Enum):
    UNKNOWN = "unclassified"
    ORDINARY = "ordinary chat"
    PRIVATE = "local only"


class Reason(Enum):
    OVERRIDE = "different provider requested"
    UNSUPPORTED = "unsupported provider or capability"
    UNAVAILABLE = "provider unavailable or unverified"
    LOCAL_ONLY = "local processing required"
    CONSENT = "cloud conversation approval required"
    SEPARATE = "requires a separate approval flow"
    LOCAL_TOOL = "handle without a language model"


@dataclass(frozen=True, slots=True)
class Request:
    """Trusted labels for one complete request, including all required context."""
    scope: Scope = Scope.UNKNOWN
    context: frozenset[str] = frozenset()
    capability: str = "text_chat"
    override: str | None = None
    local_tool: bool = False
    cloud_chat_enabled: bool = False


@dataclass(frozen=True, slots=True)
class Eligibility:
    candidates: frozenset[str]
    excluded: tuple[tuple[str, Reason], ...]


def _cloud_block(request, preferences, session_approved):
    if request.scope is not Scope.ORDINARY or preferences.cloud_chat == "never":
        return Reason.LOCAL_ONLY
    if request.cloud_chat_enabled is not True:
        return Reason.CONSENT
    rules = {preferences.sharing_rule(category) for category in request.context}
    if "local_only" in rules:
        return Reason.LOCAL_ONLY
    # The router never handles one-time sharing or substitutes for /review.
    if rules - {"authorized"}:
        return Reason.SEPARATE
    if preferences.cloud_chat == "ordinary_only":
        return None
    if preferences.cloud_chat == "ask_session" and session_approved is True:
        return None
    return Reason.CONSENT


def _block(name, provider, request, preferences, session_approved):
    if request.local_tool:
        return Reason.LOCAL_TOOL
    if request.override is not None and request.override != name:
        return Reason.OVERRIDE
    if name not in ("ollama", "codex") or provider.cloud is not (name == "codex"):
        return Reason.UNSUPPORTED
    if request.capability not in provider.capabilities:
        return Reason.UNSUPPORTED
    # A local read never authorizes sending the content to either model.
    restricted = {"camera", "microphone", "file_contents", "screen_contents", "credentials"}
    if request.context.intersection(restricted) or request.capability != "text_chat":
        return Reason.SEPARATE
    if not provider.model:
        return Reason.UNAVAILABLE
    if provider.cloud:
        reason = _cloud_block(request, preferences, session_approved)
        if reason:
            return reason
        if provider.status is not Status.CONNECTED:
            return Reason.UNAVAILABLE
    elif provider.status is not Status.INSTALLED:
        return Reason.UNAVAILABLE
    return None


def evaluate(request: Request, providers: Mapping[str, Provider],
             preferences: RoutingPreferences, *, session_approved=False) -> Eligibility:
    """Return unranked suggestions only. No selection grants permission to send.

    The Ollama candidate always denotes the verified loopback adapter. A future
    dispatcher must recheck its local model before use. No fallback is implicit.
    """
    excluded = []
    candidates = set()
    for name, provider in providers.items():
        reason = _block(name, provider, request, preferences, session_approved)
        if reason is None:
            candidates.add(name)
        else:
            excluded.append((name, reason))
    return Eligibility(frozenset(candidates), tuple(excluded))
