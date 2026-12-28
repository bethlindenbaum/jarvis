"""Interactive sandbox. Never reads a real desktop."""
from wayne.actions.permissions import Decision
from wayne.brain import ModelError
from .simulation import Action, Controller
from .planner import suggest

HELP = """Simulation only. External monitor on the left, MacBook on the right.
Try: Move Safari to my laptop.  (Plain text uses local Ollama.)
Offline commands:
  /show                  /place w1 macbook left
  /focus w2              /open Calculator
  /minimize w3           /restore w3
  /undo                  /stop                  exit
Use external or macbook and keep, left, right or fill. Fill is windowed.
At any approval prompt, Enter, /stop or Ctrl+C cancels."""


def describe(window):
    x, y, width, height = window.rect
    return (f"{window.id} {window.app} on {window.display} at ({x}, {y}), "
            f"{width} × {height}" + (" minimized" if window.minimized else ""))


def show(state):
    for screen in state.displays:
        print(f"{screen.id}  {screen.width} × {screen.height}")
        for w in state.windows:
            if w.display == screen.id:
                print("  " + describe(w) + ("  [focused]" if w.id == state.active else ""))


def preview(plan):
    print(f"Simulation only · {plan.action.kind} · once")
    for w in plan.after.windows:
        if w not in plan.before.windows:
            previous = next((old for old in plan.before.windows if old.id == w.id), None)
            if previous:
                print("Before  " + describe(previous))
            print("After   " + describe(w))
    if plan.before.active != plan.after.active:
        print("Focus  ", plan.before.active or "none", "→", plan.after.active or "none")


def parse(text, state):
    if not text.startswith("/"):
        return suggest(text, state)
    cmd, *args = text.split()
    if cmd == "/undo" and not args:
        return Action("undo")
    if cmd == "/place" and len(args) == 3:
        return Action("place", *args)
    if cmd in ("/open", "/focus", "/restore", "/minimize") and args:
        return Action(cmd[1:], " ".join(args))
    raise ValueError("Unknown command or arguments. Use /help.")


def run():
    controller = Controller()
    print(HELP)
    show(controller.backend.observe())
    while True:
        try:
            text = input("Simulated desktop > ").strip()
            if text in ("exit", "/exit"):
                return
            if not text:
                continue
            if text == "/show":
                show(controller.backend.observe())
                continue
            if text == "/help":
                print(HELP)
                continue
            if text == "/stop":
                controller.stop()
                print("No pending simulation.")
                continue
            action = parse(text, controller.backend.observe())
            plan = controller.propose(action)
            preview(plan)
            answer = input("Allow this simulation once? [y/N] ").strip().casefold()
            decision = Decision.APPROVE_ONCE if answer in ("y", "yes") else Decision.DENY
            print("Simulation", controller.decide(plan, decision) + ".")
        except EOFError:
            controller.stop()
            return
        except KeyboardInterrupt:
            controller.stop()
            print("\nSimulation stopped.")
        except ModelError:
            print("Local planner unavailable. Use /help for offline commands.")
        except ValueError as error:
            print(error)
