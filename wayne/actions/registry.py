"""Closed catalog of simulated actions. No file or desktop access."""
from dataclasses import dataclass
from enum import Enum
import re
from types import MappingProxyType
from typing import Callable


class Operation(Enum):
    READ = "read"


class Permission(Enum):
    READ_ONE_FILE = "read one project file"


@dataclass(frozen=True, slots=True)
class SimulatedRead:
    target: str


def _validate_file(target: str) -> None:
    # Fictional project identifiers only. Never resolve a filesystem path.
    if type(target) is not str or not re.fullmatch(
        r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)+",
        target,
    ):
        raise ValueError("Expected an exact project/file identifier")


def _verify_read(target: str, receipt: object) -> bool:
    return (type(receipt) is SimulatedRead and type(receipt.target) is str
            and receipt.target == target)


@dataclass(frozen=True, slots=True)
class ActionSpec:
    permission: Permission
    validate: Callable[[str], None]
    simulate: Callable[[str], object]
    verify: Callable[[str, object], bool]


ACTIONS = MappingProxyType({
    Operation.READ: ActionSpec(Permission.READ_ONE_FILE, _validate_file,
                               SimulatedRead, _verify_read),
})


def lookup(operation: Operation) -> ActionSpec:
    if type(operation) is not Operation or operation not in ACTIONS:
        raise ValueError("Unsupported simulated action")
    return ACTIONS[operation]
