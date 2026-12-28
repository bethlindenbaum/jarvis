"""Immutable desktop observations. All coordinates are fictional logical points."""
from dataclasses import dataclass, replace
from threading import Lock

from wayne.actions.permissions import Decision


@dataclass(frozen=True)
class Display:
    id: str
    x: int
    width: int
    height: int


@dataclass(frozen=True)
class Window:
    id: str
    app: str
    display: str
    rect: tuple[int, int, int, int]
    minimized: bool = False


@dataclass(frozen=True)
class State:
    displays: tuple[Display, ...]
    windows: tuple[Window, ...]
    active: str | None

    def window(self, target):
        matches = [w for w in self.windows if target in (w.id, w.app)]
        if len(matches) > 1:
            raise ValueError("Choose one window by ID: " + ", ".join(w.id for w in matches))
        if not matches:
            raise ValueError("No matching simulated window. Use /show.")
        return matches[0]

    def screen(self, target):
        matches = [d for d in self.displays if d.id == target]
        if len(matches) != 1:
            raise ValueError("Choose a connected simulated display.")
        return matches[0]


INITIAL = State((Display("external", -1920, 1920, 1080), Display("macbook", 0, 1440, 900)),
                (Window("w1", "Safari", "external", (-1840, 40, 1200, 800)),
                 Window("w2", "VS Code", "macbook", (40, 30, 1050, 760)),
                 Window("w3", "Notes", "external", (-600, 60, 560, 700)),
                 Window("w4", "Terminal", "macbook", (180, 200, 900, 500))), "w2")
APPS = ("Safari", "VS Code", "Notes", "Terminal", "Calculator", "TextEdit")


@dataclass(frozen=True)
class Action:
    kind: str
    target: str = ""
    display: str = ""
    layout: str = ""


@dataclass(frozen=True)
class Plan:
    action: Action
    before: State
    after: State


def position(window, display, layout):
    x, y, width, height = window.rect
    if layout == "keep":
        if width > display.width or height > display.height:
            raise ValueError("Window would not fit. Choose a different layout.")
        x = display.x + (display.width - width) // 2
        y = (display.height - height) // 2
    elif layout in ("left", "right", "fill"):
        x, y, width, height = display.x, 0, display.width, display.height
        if layout != "fill":
            width //= 2
            if layout == "right":
                x += display.width - width
    else:
        raise ValueError("Choose keep, left, right or fill.")
    return replace(window, display=display.id, rect=(x, y, width, height))


def predict(state, action):
    kind, target = action.kind, action.target
    if not target or (kind != "place" and (action.layout or action.display)):
        raise ValueError("Invalid desktop action.")
    if kind == "open":
        if target not in APPS:
            raise ValueError("Unknown simulated application.")
        if not any(w.app == target for w in state.windows):
            screen = state.screen("macbook")
            window = Window("w" + str(len(state.windows)+1), target, screen.id,
                            (80, 80, 380, 480))
            if any(w.id == window.id for w in state.windows):
                raise ValueError("Window identity conflict.")
            return replace(state, windows=state.windows + (window,), active=window.id)
        kind = "focus"
    window = state.window(target)
    active = state.active
    if kind == "place":
        updated = position(window, state.screen(action.display), action.layout)
    elif kind in ("focus", "restore", "minimize"):
        updated = replace(window, minimized=kind == "minimize")
        if kind == "focus":
            active = window.id
        elif updated.minimized and active == window.id:
            active = None
    else:
        raise ValueError("Unsupported desktop operation.")
    return replace(state, active=active, windows=tuple(
        updated if w.id == window.id else w for w in state.windows))


class Simulator:
    """A single in-memory state swap. Never inject an OS driver here."""
    def __init__(self, initial=INITIAL):
        self._state = initial

    def observe(self):
        return self._state

    def apply(self, before, after):
        if self._state != before:
            return False
        self._state = after
        return True


class Controller:
    def __init__(self, backend=None):
        self.backend = backend or Simulator()
        self.pending = None
        self.undo = []
        self.lock = Lock()

    def stop(self):
        with self.lock:
            self.pending = None

    def propose(self, action):
        with self.lock:
            self.pending = None
            before = self.backend.observe()
            if action == Action("undo"):
                if not self.undo or self.undo[-1].after != before:
                    raise ValueError("No unchanged layout to restore.")
                after = self.undo[-1].before
            else:
                after = predict(before, action)
            if after == before:
                raise ValueError("Already in that state.")
            plan = Plan(action, before, after)
            self.pending = plan
            return plan

    def decide(self, plan, decision=Decision.DENY):
        with self.lock:
            current, self.pending = self.pending, None
            if current is None or plan is not current:
                return "expired"
            if decision is not Decision.APPROVE_ONCE:
                return "declined"
            if self.backend.observe() != plan.before:
                return "changed"
            try:
                applied = self.backend.apply(plan.before, plan.after)
                actual = self.backend.observe()
            except (OSError, RuntimeError):
                self.undo.clear()
                return "unverified"
            if not applied or actual != plan.after:
                self.undo.clear()
                return "unverified"
            if plan.action.kind == "undo":
                self.undo.pop()
            elif len(actual.windows) != len(plan.before.windows):
                # Geometry undo must never close an application.
                self.undo.clear()
            else:
                self.undo = self.undo[-9:] + [plan]
            return "verified"
