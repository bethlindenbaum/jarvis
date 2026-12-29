"""Local, opt-in focus commands for the interactive Mac launcher."""
import json
from pathlib import Path
import re
import select
import subprocess
import sys

from wayne.desktop.inventory import clean

HELP = "Use focus Safari, /windows Safari, /focus #1 or /back. Focus commands only switch existing targets."
MESSAGES = {
    "cancelled": "Cancelled. No focus change requested.",
    "changed": "Selection changed or expired. List the windows again.",
    "unverified": "Could not verify focus. The desktop may have changed. No automatic retry.",
    "already": "Already in front.",
    "noPrevious": "No previous target in this launcher session.",
    "missing": "No matching running app. Use the exact name from /running in inventory mode.",
    "ambiguous": "Multiple running apps match. No change requested.",
    "access": "Individual windows need macOS Accessibility access. App focus still works without it.",
    "unavailable": "Window details unavailable. No change requested.",
}


def request(text):
    if text.casefold() in ("/back", "back"):
        return dict(command="back")
    match = re.fullmatch(r"/?(focus|switch to|windows) (.{1,100})", text, re.I)
    if not match:
        return None
    action, name = match[1].casefold(), match[2].strip()
    if not name or not name.isprintable():
        return None
    if action == "windows":
        return dict(command="list", name=name)
    if name.startswith("#"):
        if not re.fullmatch(r"#[1-9][0-9]{0,7}", name):
            return None
        return dict(command="select", id=int(name[1:]))
    return dict(command="app", name=name)


class Focus:
    def __init__(self):
        self.process = None

    def close(self):
        process, self.process = self.process, None
        if process:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            process.stdin.close()
            process.stdout.close()

    def call(self, data):
        if self.process is None:
            if sys.platform != "darwin":
                raise OSError
            self.process = subprocess.Popen(
                ["/usr/bin/swift", str(Path(__file__).with_suffix(".swift").resolve())],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                start_new_session=True)
        proc = self.process
        proc.stdin.write(json.dumps(data).encode() + b"\n")
        proc.stdin.flush()
        if not select.select([proc.stdout], [], [], 35)[0]:
            raise TimeoutError
        return json.loads(proc.stdout.readline())

    def handle(self, data):
        try:
            response = self.call(data)
            status = response["status"]
            if status == "listed":
                print("Launcher window numbers are separate from inventory IDs.")
                if not response["windows"]:
                    print("No standard windows reported. The app is running.")
                for row in response["windows"]:
                    state = ("unknown" if row["minimized"] is None else
                             "minimized" if row["minimized"] else "focused" if row["focused"] else "open")
                    print(f"#{int(row['id'])} {clean(row['name'])} · {clean(row['geometry'])} · {state}")
                return
            if status != "preview":
                print(MESSAGES.get(status, "Unexpected focus response. No action approved."))
                return
            label = clean(response["name"])
            if response["specific"]:
                label += " window " + clean(response["geometry"])
            else:
                label += " (app only)"
            verb = "Restore and focus" if response["minimized"] else "Focus"
            try:
                yes = input(f"{verb} {label} once? [y/N] ").strip().casefold() in ("y", "yes")
            except (EOFError, KeyboardInterrupt):
                yes = False
            outcome = self.call(dict(command="apply" if yes else "cancel"))["status"]
            if yes and outcome == "verified":
                print(f"Verified focus on {label}.")
            else:
                print(MESSAGES.get(outcome, "Focus unverified. No automatic retry."))
        except (OSError, ValueError, KeyError, TypeError, KeyboardInterrupt):
            self.close()
            print("Focus helper stopped. Check your desktop before retrying.")
