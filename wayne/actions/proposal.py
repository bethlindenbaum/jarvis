"""Model a single permission decision against an in-memory fictional project."""
from dataclasses import dataclass
from enum import Enum
import re


class Operation(Enum):
    READ = "read"


class Outcome(Enum):
    DENIED = "denied"
    INVALID = "changed or expired"
    SIMULATED = "simulated"


@dataclass(frozen=True, slots=True)
class Proposal:
    operation: Operation
    target: str

    def __post_init__(self):
        # Fictional project identifiers only. Never resolve a filesystem path.
        if self.operation is not Operation.READ:
            raise ValueError("Only simulated reads are supported")
        if type(self.target) is not str or not re.fullmatch(
            r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)+",
            self.target,
        ):
            raise ValueError("Expected an exact project/file identifier")

    def preview(self):
        return f"Simulation only. Allow one {self.operation.value} of {self.target}?"


@dataclass(frozen=True, slots=True)
class Result:
    proposal: Proposal
    outcome: Outcome


class Simulation:
    """Only the latest preview in this session can receive a decision."""

    def __init__(self):
        self._pending = None

    def propose(self, operation, target):
        self._pending = None
        proposal = Proposal(operation, target)
        self._pending = proposal
        return proposal

    def decide(self, proposal, *, approved=False):
        # Consume before checking. A replacement, even with identical text,
        # cannot inherit a decision made for an earlier preview.
        pending, self._pending = self._pending, None
        if pending is None or proposal is not pending:
            return Result(proposal, Outcome.INVALID)
        if approved is not True:
            return Result(proposal, Outcome.DENIED)
        return Result(proposal, Outcome.SIMULATED)
