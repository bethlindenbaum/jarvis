"""Read-only provider inventory for routing experiments. No request dispatch."""
from contextlib import closing
from dataclasses import dataclass, replace
from enum import Enum
from types import MappingProxyType

import config
from wayne.brain import ModelError, OllamaProvider
from wayne.providers import codex_adapter


class Status(Enum):
    UNKNOWN = "not checked"
    INSTALLED = "installed on local Ollama"
    CONFIGURED = "configured, connection unverified"
    CONNECTED = "connected"
    PAUSED = "paused"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class Provider:
    model: str | None
    cloud: bool
    capabilities: frozenset[str]
    preferred_for: frozenset[str]
    input_tokens: int | None = None
    reply_reserve: int | None = None
    history_pairs: int | None = None
    dialogue_bytes: int | None = None
    status: Status = Status.UNKNOWN


def catalog():
    """Wayne adapter capabilities and budgets, independent of live availability."""
    shared = frozenset({"text_chat", "falcon_proposal", "falcon_review"})
    return MappingProxyType({
        "ollama": Provider(
            model=config.MODEL, cloud=False,
            capabilities=shared | {"json_mode"},
            preferred_for=frozenset({"simple_chat", "offline"}),
            input_tokens=config.INPUT_BUDGET, reply_reserve=config.REPLY_RESERVE,
        ),
        "codex": Provider(
            model=None, cloud=True,
            capabilities=shared | {"cancel_sample"},
            preferred_for=frozenset({"nuanced_chat", "technical_reasoning", "teaching"}),
            history_pairs=config.CODEX_HISTORY_PAIRS, dialogue_bytes=config.CODEX_DIALOGUE_BYTES,
        ),
    })


def _local_status(model):
    # Only the verified loopback adapter is represented here. Never infer
    # privacy from the ordinary chat client's environment or its model name.
    if not model:
        return Status.UNAVAILABLE
    try:
        with closing(OllamaProvider._local_client(model)):
            return Status.INSTALLED
    except (ModelError, OSError, ValueError):
        return Status.UNAVAILABLE


def _codex_status(connection):
    # Accept an already prepared Wayne connection. Never start a writer,
    # authenticate, read the starter ID or spend a sample to test availability.
    if connection is not None:
        if connection.server is None:
            return Status.PAUSED, None
        return Status.CONNECTED, connection.model
    try:
        codex_adapter.codex_executable()
        from wayne.providers import codex_chat
        starter = codex_chat.STARTER
        if starter.is_file() and starter.stat().st_size > 0:
            return Status.CONFIGURED, None
    except (ModelError, OSError):
        pass
    return Status.UNAVAILABLE, None


def snapshot(*, connection=None, paused=False):
    """Explicit local checks only. No messages, history or approval state."""

    providers = catalog()
    local = providers["ollama"]
    status, model = (Status.PAUSED, None) if paused else _codex_status(connection)
    return MappingProxyType({
        "ollama": replace(local, status=_local_status(local.model)),
        "codex": replace(providers["codex"], status=status, model=model),
    })


if __name__ == "__main__":
    for name, info in snapshot().items():
        print(f"{name}: {info.status.value} ({info.model or 'model unknown'})")
        print("  " + ", ".join(sorted(info.capabilities)))
