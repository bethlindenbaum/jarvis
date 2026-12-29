"""Opt-in real app launches. Only the local interactive terminal grants approval."""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys
from threading import Lock
from time import monotonic, sleep

from wayne.actions.permissions import Decision
from wayne.desktop import focus, interpret
from wayne.brain import ModelError

APPS = ("Calculator", "TextEdit", "Safari")
HELP = ("Type Open Calculator, Open TextEdit, Open Safari, or exit. "
        "For a running app, 'Open another Safari window' requests one immediately. "
        "Ordinary opens bring an existing window forward. Unrecognized placement phrases use local Ollama.")
STATUS = {
    "missing": "is unavailable at its expected system location.",
    "conflict": "could not be identified safely. No launch requested.",
    "starting": "is already starting. No new launch requested.",
    "running": "is already running. No new launch requested.",
}


def window_request(text):
    match = re.fullmatch(
        r"/?(?:open|launch) (?:(a new|new|another|a) )?(Calculator|TextEdit|Safari) window[.!]?",
        text.strip(), flags=re.IGNORECASE | re.ASCII)
    if match:
        app = next(a for a in APPS if a.lower() == match[2].lower())
        return app, (match[1] or "").lower() in {"a new", "new", "another"}
    return parse(text), False


def parse(text):
    match = re.fullmatch(r"/?(?:open|launch) (Calculator|TextEdit|Safari)[.!]?", text.strip(),
                         flags=re.IGNORECASE | re.ASCII)
    if match:
        return next(app for app in APPS if app.lower() == match[1].lower())
    return None


def helper(command, app):
    if sys.platform != "darwin" or app not in APPS or command not in ("inspect", "launch"):
        raise ValueError("Unsupported Mac application request.")
    path = Path(__file__).with_name("launch.swift").resolve()
    try:
        result = subprocess.run(["/usr/bin/swift", str(path), command, app],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                                check=True, text=True)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return "unverified"
    return result.stdout.strip()


@dataclass(frozen=True)
class Proposal:
    app: str


class Running(str):
    """Already-running outcome, distinct from a string error message."""


class Launcher:
    def __init__(self):
        self._pending = None
        self._lock = Lock()

    def propose(self, app):
        with self._lock:
            self._pending = None
            status = helper("inspect", app)
            if status == "running":
                return Running(f"{app} {STATUS[status]}")
            if status != "ready":
                return f"{app} " + STATUS.get(status, "status unavailable. No launch requested.")
            plan = Proposal(app)
            self._pending = plan, app, monotonic() + 60
            return plan

    def decide(self, plan, decision=Decision.DENY):
        with self._lock:
            pending, self._pending = self._pending, None
            if (not pending or plan is not pending[0] or plan.app != pending[1]
                    or monotonic() >= pending[2]):
                return "Approval expired. No launch requested."
            if decision is not Decision.APPROVE_ONCE:
                return "Cancelled. No launch requested."
            app = pending[1]
            # The helper rechecks identity and running state before dispatch.
            status = helper("launch", app)
            if status in STATUS:
                return f"{app} " + STATUS[status]
            if status == "requested":
                for attempt in range(3):
                    if attempt:
                        sleep(.4)
                    observed = helper("inspect", app)
                    if observed == "running":
                        return f"Verified {app} is running."
                    if observed not in ("ready", "starting"):
                        break
            return f"Could not verify {app}. It may have opened. No automatic retry."


def existing(switcher, app, explicit):
    """A direct launcher request is scoped to this one verified target."""
    try:
        reply = switcher.call(dict(command="openAdditional" if explicit else "openExisting", name=app))
        status = reply["status"]
        if (not explicit or app == "Calculator") and status in ("preview", "already"):
            print(f"{app} is already open.")
            if status == "already":
                print("Already in front.")
                return
            result = switcher.call(dict(command="apply"))["status"]
            if result in ("already", "verified"):
                print(f"{app} is in front.")
            else:
                print(focus.MESSAGES.get(result, "Focus unverified."))
            return
        if status != "offer" or app not in ("Safari", "TextEdit"):
            print(focus.MESSAGES.get(status, "Window support unavailable. No action requested."))
            return
        count = reply["count"]
        if type(count) is not int or count < 0:
            raise ValueError
        if count and not explicit:
            switcher.call(dict(command="cancel"))
            print("Existing window could not be focused. No new window requested.")
            return
        result = switcher.call(dict(command="create"))
        if (result["status"] == "created" and type(result.get("count")) is int
                and result["count"] == count + 1):
            print(f"Verified one new {app} window. {count + 1} open.")
        elif result["status"] == "changed":
            print("App, menu or window selection changed or expired. No new window requested.")
        else:
            print("Could not verify one new window. Check the app before retrying.")
    except (OSError, ValueError, KeyError, TypeError, KeyboardInterrupt):
        switcher.close()
        print("Window request interrupted. Check the app before retrying.")


def run():
    print("Real Mac controls. Starting a closed application requires approval.")
    if not sys.stdin.isatty():
        print("Use an interactive terminal for launch approval.")
        return
    print(HELP, focus.HELP)
    switcher = focus.Focus()
    try:
        interact(switcher)
    finally:
        switcher.close()


def interact(switcher):
    launcher = Launcher()
    while True:
        try:
            text = input("Mac launcher > ").strip()
            if text in ("exit", "/exit"):
                return
            if not dispatch(text, switcher, launcher):
                print(HELP, focus.HELP)
        except EOFError:
            return
        except KeyboardInterrupt:
            print("Stopped. If a launch had started, check the app before retrying.")
            return


def dispatch(text, switcher, launcher, *, suggest=True):
    """Run one typed launcher request. Never interpret generated chat output."""
    query = focus.request(text)
    if query:
        switcher.handle(query)
        return True
    app, explicit = window_request(text)
    if not app:
        if not suggest:
            return False
        try:
            proposal = interpret.suggest(text)
        except ModelError:
            print("Local model unavailable. Use /place #1 macbook left with your window number.")
        except ValueError as error:
            print(error)
        else:
            if proposal:
                print("Local model suggestion. Check the window and layout before approving.")
                switcher.handle(proposal)
            else:
                return False
        return True
    plan = launcher.propose(app)
    if isinstance(plan, Running):
        existing(switcher, app, explicit)
        return True
    if isinstance(plan, str):
        print(plan)
        return True
    print(f"Open {app} on this Mac. The app may restore its previous windows.")
    try:
        answer = input("Allow once? [y/N] ").strip().casefold()
    except (KeyboardInterrupt, EOFError):
        print(launcher.decide(plan))
        return True
    decision = Decision.APPROVE_ONCE if answer in ("y", "yes") else Decision.DENY
    print(launcher.decide(plan, decision))
    return True
