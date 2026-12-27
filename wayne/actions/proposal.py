"""Model a single permission decision against an in-memory fictional project."""
from dataclasses import dataclass
from enum import Enum
from .registry import Operation, Permission, lookup


class Outcome(Enum):
    DENIED = "denied"
    INVALID = "changed or expired"
    UNVERIFIED = "unverified simulation"
    SIMULATED = "simulated"


@dataclass(frozen=True, slots=True)
class Proposal:
    operation: Operation
    target: str

    def __post_init__(self):
        lookup(self.operation).validate(self.target)

    @property
    def permission(self) -> Permission:
        return lookup(self.operation).permission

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
        spec = lookup(proposal.operation)
        receipt = spec.simulate(proposal.target)
        if spec.verify(proposal.target, receipt) is not True:
            return Result(proposal, Outcome.UNVERIFIED)
        return Result(proposal, Outcome.SIMULATED)
