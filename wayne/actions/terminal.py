"""Local terminal approval for one simulated read. Never call a model."""
from .history import ActionHistory, Response
from .permissions import Decision, can_simulate
from .proposal import Outcome, Simulation
from .registry import ACTIONS, Operation
from .requests import Notice, read_request


def handle_simulation(text: str, history: ActionHistory | None = None) -> bool:
    if history is not None and history.command(text):
        return True
    target = read_request(text)
    if target is Notice.UNSUPPORTED:
        supported = ", ".join(spec.permission.value for spec in ACTIONS.values()
                              if can_simulate(spec.permission))
        print(f"Falcon is simulated. I can only {supported}. "
              "Changes and code execution are disabled. No action was taken.")
        return True
    if target is Notice.CLARIFY:
        print("Which simulated Falcon file? Ask me to read Falcon/src/alu.py "
              "or Falcon/README.md, one at a time.")
        return True
    if target is None:
        parts = text.split(maxsplit=2)
        if not parts or parts[0].casefold() != "/simulate":
            return False
        if len(parts) != 3 or parts[1].casefold() != "read":
            print("Usage: /simulate read Falcon/src/alu.py")
            return True
        target = parts[2]

    session = Simulation()
    try:
        proposal = session.propose(Operation.READ, target)
    except (ValueError, PermissionError) as error:
        print(f"Simulation rejected. {error}.")
        return True

    operation, target = proposal.operation, proposal.target
    print("\nSimulation only. No file will be opened.")
    print(f"Action:     {proposal.permission.value}")
    print(f"Target:     {proposal.target}")
    print(f"Permission: {proposal.level.value}")
    print("Scope:      Once")
    try:
        answer = input("Allow this simulation? [y/N] ").strip().casefold()
    except (KeyboardInterrupt, EOFError):
        print()
        response = Response.CANCELLED
    else:
        response = Response.APPROVED if answer in ("y", "yes") else Response.DECLINED
    decision = Decision.APPROVE_ONCE if response is Response.APPROVED else Decision.DENY
    result = session.decide(proposal, decision=decision)
    if history is not None:
        history.record(operation, target, response, result.outcome)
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
