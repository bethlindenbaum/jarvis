"""Opt-in real app launches. Only the local interactive terminal grants approval."""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys
from threading import Lock
from time import monotonic, sleep

from wayne.actions.permissions import Decision
from wayne.desktop import focus

APPS = ("Calculator", "TextEdit", "Safari")
HELP = "Type Open Calculator, Open TextEdit, Open Safari, or exit."
STATUS = {
    "missing": "is unavailable at its expected system location.",
    "conflict": "could not be identified safely. No launch requested.",
    "starting": "is already starting. No new launch requested.",
    "running": "is already running. No new launch requested.",
}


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


class Launcher:
    def __init__(self):
        self._pending = None
        self._lock = Lock()

    def propose(self, app):
        with self._lock:
            self._pending = None
            status = helper("inspect", app)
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


def run():
    print("Real Mac controls. Launch and focus changes need one-time approval.")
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
            query = focus.request(text)
            if query:
                switcher.handle(query)
                continue
            app = parse(text)
            if not app:
                print(HELP, focus.HELP)
                continue
            plan = launcher.propose(app)
            if isinstance(plan, str):
                print(plan)
                continue
            print(f"Open {app} on this Mac. The app may restore its previous windows.")
            try:
                answer = input("Allow once? [y/N] ").strip().casefold()
            except (KeyboardInterrupt, EOFError):
                print(launcher.decide(plan))
                continue
            decision = Decision.APPROVE_ONCE if answer in ("y", "yes") else Decision.DENY
            print(launcher.decide(plan, decision))
        except EOFError:
            return
        except KeyboardInterrupt:
            print("Stopped. If a launch had started, check the app before retrying.")
            return
