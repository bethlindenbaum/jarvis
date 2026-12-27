"""Local terminal approval for one simulated read. Never call a model."""
from .permissions import Decision
from .proposal import Outcome, Simulation
from .registry import Operation


def handle_simulation(text: str) -> bool:
    parts = text.split(maxsplit=2)
    if not parts or parts[0].casefold() != "/simulate":
        return False

    session = Simulation()
    if len(parts) != 3 or parts[1].casefold() != "read":
        print("Usage: /simulate read Falcon/src/alu.py")
        return True
    try:
        proposal = session.propose(Operation.READ, parts[2])
    except (ValueError, PermissionError) as error:
        print(f"Simulation rejected. {error}.")
        return True

    print("\nSimulation only. No file will be opened.")
    print(f"Action:     {proposal.permission.value}")
    print(f"Target:     {proposal.target}")
    print(f"Permission: {proposal.level.value}")
    print("Scope:      Once")
    try:
        answer = input("Allow this simulation? [y/N] ").strip().casefold()
    except (KeyboardInterrupt, EOFError):
        print()
        answer = ""
    decision = Decision.APPROVE_ONCE if answer in ("y", "yes") else Decision.DENY
    result = session.decide(proposal, decision=decision)
    print({
        Outcome.DENIED: "Simulation cancelled.",
        Outcome.INVALID: "Proposal changed or expired. Simulation cancelled.",
        Outcome.FAILED: "Simulation failed. Run the command again to request a new approval.",
        Outcome.UNVERIFIED: "Simulation result could not be verified. Contents withheld.",
        Outcome.NOT_FOUND: "File not found in the simulated project.",
        Outcome.SIMULATED: "Simulated read verified. Fictional contents follow.",
    }[result.outcome])
    if result.outcome is Outcome.SIMULATED:
        print(result.content)
    return True
