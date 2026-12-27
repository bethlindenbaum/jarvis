"""Closed catalog of simulated actions. No file or desktop access."""
from dataclasses import dataclass
from enum import Enum
import re
from types import MappingProxyType
from typing import Callable

from .fixtures import FILES
from .permissions import Permission


class Operation(Enum):
    READ = "read"


@dataclass(frozen=True, slots=True)
class SimulatedRead:
    target: str
    content: str | None = None


def _read(target: str) -> SimulatedRead:
    return SimulatedRead(target, FILES.get(target))


def _validate_file(target: str) -> None:
    # Fictional project identifiers only. Never resolve a filesystem path.
    if type(target) is not str or not re.fullmatch(
        r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)+",
        target,
    ):
        raise ValueError("Expected an exact project/file identifier")


def _verify_read(target: str, receipt: object) -> bool:
    return (type(receipt) is SimulatedRead and type(receipt.target) is str
            and receipt.target == target
            and (receipt.content is None or type(receipt.content) is str)
            and receipt.content == FILES.get(target))


@dataclass(frozen=True, slots=True)
class ActionSpec:
    permission: Permission
    validate: Callable[[str], None]
    simulate: Callable[[str], SimulatedRead]
    verify: Callable[[str, object], bool]


ACTIONS = MappingProxyType({
    Operation.READ: ActionSpec(Permission.READ_ONE_FILE, _validate_file,
                               _read, _verify_read),
})


def lookup(operation: Operation) -> ActionSpec:
    if type(operation) is not Operation or operation not in ACTIONS:
        raise ValueError("Unsupported simulated action")
    return ACTIONS[operation]
