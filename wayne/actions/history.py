"""Session-local metadata for terminal simulations. Never store a Result or Proposal."""
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .proposal import Outcome
from .registry import Operation


class Response(Enum):
    APPROVED = "approved"
    DECLINED = "declined"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class Entry:
    time: str
    operation: Operation
    target: str
    response: Response
    outcome: Outcome


class ActionHistory:
    def __init__(self):
        self._entries = deque(maxlen=50)

    def record(self, operation, target, response, outcome):
        self._entries.append(Entry(datetime.now().astimezone().isoformat(timespec="seconds"),
                                   operation, target, response, outcome))

    def command(self, text):
        args = text.casefold().split()
        if args[:1] != ["/actions"]:
            return False
        if args == ["/actions", "clear"]:
            self._entries.clear()
            print("Simulation history cleared.")
        elif len(args) != 1:
            print("Use /actions or /actions clear.")
        elif not self._entries:
            print("No simulated actions this session.")
        else:
            print("Local simulation history (latest 50, oldest first)")
            for item in self._entries:
                print(f"{item.time} | {item.operation.value} {item.target} | "
                      f"{item.response.value} | {item.outcome.value}")
        return True
