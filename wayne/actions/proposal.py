"""Model a single permission decision against an in-memory fictional project."""
from dataclasses import dataclass
from enum import Enum
from threading import Lock

from .permissions import Decision, Level, Permission, can_simulate, level_for
from .registry import Operation, lookup


class Outcome(Enum):
    DENIED = "denied"
    INVALID = "changed or expired"
    FAILED = "simulation failed"
    UNVERIFIED = "unverified simulation"
    NOT_FOUND = "not found"
    SIMULATED = "simulated"


@dataclass(frozen=True, slots=True)
class Proposal:
    operation: Operation
    target: str

    def __post_init__(self):
        spec = lookup(self.operation)
        if not can_simulate(spec.permission):
            raise PermissionError("Permission unavailable for simulation")
        spec.validate(self.target)

    @property
    def permission(self) -> Permission:
        return lookup(self.operation).permission

    @property
    def level(self) -> Level:
        return level_for(self.permission)

    def preview(self):
        return f"Simulation only. Allow one {self.operation.value} of {self.target}?"


@dataclass(frozen=True, slots=True)
class Result:
    proposal: Proposal
    outcome: Outcome
    content: str | None = None


class Simulation:
    """Only the latest preview in this session can receive a decision."""

    def __init__(self):
        self._lock = Lock()
        self._pending = None

    def propose(self, operation, target):
        with self._lock:
            self._pending = None
            proposal = Proposal(operation, target)
            # Keep the original immutable values independently of the preview.
            self._pending = (proposal, operation, target)
            return proposal

    def decide(self, proposal, *, decision: Decision = Decision.DENY):
        # Consume before checking. A replacement, even with identical text,
        # cannot inherit a decision made for an earlier preview.
        with self._lock:
            pending, self._pending = self._pending, None
        if pending is None or proposal is not pending[0]:
            return Result(proposal, Outcome.INVALID)
        _, operation, target = pending
        if (proposal.operation is not operation or type(proposal.target) is not str
                or proposal.target != target):
            return Result(proposal, Outcome.INVALID)
        if decision is not Decision.APPROVE_ONCE:
            return Result(proposal, Outcome.DENIED)
        spec = lookup(operation)
        if not can_simulate(spec.permission):
            return Result(proposal, Outcome.DENIED)
        # Keep failures at the action boundary. Diagnostics can contain file text.
        try:
            receipt = spec.simulate(target)
        except Exception:
            return Result(proposal, Outcome.FAILED)
        try:
            if spec.verify(target, receipt) is not True:
                return Result(proposal, Outcome.UNVERIFIED)
            content = receipt.content
        except Exception:
            return Result(proposal, Outcome.UNVERIFIED)
        if content is None:
            return Result(proposal, Outcome.NOT_FOUND)
        return Result(proposal, Outcome.SIMULATED, content)
