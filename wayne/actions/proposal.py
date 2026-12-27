"""Model a single permission decision against an in-memory fictional project."""
from dataclasses import dataclass
from enum import Enum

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
        self._pending = None

    def propose(self, operation, target):
        self._pending = None
        proposal = Proposal(operation, target)
        self._pending = proposal
        return proposal

    def decide(self, proposal, *, decision: Decision = Decision.DENY):
        # Consume before checking. A replacement, even with identical text,
        # cannot inherit a decision made for an earlier preview.
        pending, self._pending = self._pending, None
        if pending is None or proposal is not pending:
            return Result(proposal, Outcome.INVALID)
        if decision is not Decision.APPROVE_ONCE:
            return Result(proposal, Outcome.DENIED)
        spec = lookup(proposal.operation)
        if not can_simulate(spec.permission):
            return Result(proposal, Outcome.DENIED)
        # Keep failures at the action boundary. Diagnostics can contain file text.
        try:
            receipt = spec.simulate(proposal.target)
        except Exception:
            return Result(proposal, Outcome.FAILED)
        try:
            if spec.verify(proposal.target, receipt) is not True:
                return Result(proposal, Outcome.UNVERIFIED)
            content = receipt.content
        except Exception:
            return Result(proposal, Outcome.UNVERIFIED)
        if content is None:
            return Result(proposal, Outcome.NOT_FOUND)
        return Result(proposal, Outcome.SIMULATED, content)
