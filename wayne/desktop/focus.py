"""Local, opt-in focus commands for the interactive Mac launcher."""
import json
from pathlib import Path
import re
import select
import subprocess
import sys

from wayne.desktop.inventory import clean
from . import placement

HELP = "Use focus Safari, /windows, /windows Safari, /focus #1 or /back. Use /minimize #1, /restore #1 or /maximize #1. Try Move Safari to my other monitor, /place #1 macbook left or /undo."
MESSAGES = {
    "stateUnsupported": "Use a standard window outside full screen that supports minimizing.",
    "stateUnknown": "Window state unverified. Check the window before retrying.",
    "alreadyMinimized": "Window is already minimized.",
    "alreadyRestored": "Window is not minimized. Use /undo to reverse a placement.",
    "needsRestore": "This window is minimized. Use /restore with its number before placing it.",
    "restoreOnly": "Window restored. Its frame or resize permissions changed, so maximize stopped.",
    "display": "Need exactly one matching display. No move requested.",
    "unsupported": "Use a visible, movable standard window outside full screen. Check Accessibility access.",
    "tooLarge": "Window does not fit at its current size. Try fill.",
    "same": "Window already matches this layout.",
    "undoChanged": "The last window or display has changed. Undo stopped to preserve your changes.",
    "geometryOnly": "Original frame restored. Minimization unverified. Check the window.",
    "emptyUndo": "No window changes to undo in this session.",
    "layoutUnknown": "Could not verify the layout. Check the desktop before retrying.",
    "unchanged": "The window did not move or resize.",
    "cancelled": "Cancelled. No focus change requested.",
    "changed": "Window or display changed, or approval expired. Check /windows and try again.",
    "unverified": "Could not verify focus. The desktop may have changed. No automatic retry.",
    "already": "Already in front.",
    "noPrevious": "No previous target in this launcher session.",
    "missing": "No matching running app. Use the exact name from /running in inventory mode.",
    "ambiguous": "Multiple running apps match. No change requested.",
    "access": "Individual windows need macOS Accessibility access. App focus still works without it.",
    "unavailable": "Window details unavailable. No change requested.",
}


def request(text):
    if text.casefold() == "/windows":
        return dict(command="list")
    if text.casefold() == "/undo":
        return dict(command="undo")
    place = re.fullmatch(r"/place #([1-9][0-9]{0,7}) (macbook|external) (keep|left|right|fill)", text.casefold())
    if place:
        return dict(command="place", id=int(place[1]), display=place[2], mode=place[3])
    if text.casefold() in ("/back", "back"):
        return dict(command="back")
    match = re.fullmatch(r"/?(focus|switch to|windows) (.{1,100})", text, re.I)
    if not match:
        return placement.parse(text)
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
        self.highest_id = 0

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
                ["/usr/bin/swift", str(Path(__file__).with_suffix(".swift").resolve()), str(self.highest_id)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                start_new_session=True)
        proc = self.process
        proc.stdin.write(json.dumps(data).encode() + b"\n")
        proc.stdin.flush()
        if not select.select([proc.stdout], [], [], 35)[0]:
            raise TimeoutError
        response = json.loads(proc.stdout.readline())
        if not isinstance(response, dict) or not isinstance(response.get("status"), str):
            raise ValueError("Invalid helper response")
        if response["status"] == "listed":
            ids = [row["id"] for row in response["windows"]]
            if any(type(i) is not int or i < 1 for i in ids) or len(ids) != len(set(ids)):
                raise ValueError("Invalid window IDs")
            self.highest_id = max([self.highest_id, *ids])
        return response

    def handle(self, data):
        try:
            if data["command"] in ("place", "minimize", "restore"):
                data = placement.resolve(self, data, MESSAGES)
                if data is None:
                    return
            response = self.call(data)
            status = response["status"]
            undo_state = data["command"] == "undo" and status == "undoStatePreview"
            if data["command"] in ("minimize", "restore") or undo_state:
                action = response["action"] if undo_state else data["command"]
                if action not in ("minimize", "restore") or (not undo_state and
                        (status != "statePreview" or response.get("action") != action)):
                    print(MESSAGES.get(status, MESSAGES["stateUnknown"]))
                    return
                label = "Undo → " + action if undo_state else f"{action.capitalize()} #{data['id']}"
                print(f"{label} · {clean(response['name'])} · {clean(response['geometry'])}")
                try:
                    yes = input("Apply once within 60 seconds? [y/N] ").strip().casefold() in ("y", "yes")
                except (KeyboardInterrupt, EOFError):
                    yes = False
                result = self.call(dict(command="applyState" if yes else "cancel"))["status"]
                if not yes:
                    print("Cancelled. No window change requested.")
                elif result == action + "d":
                    print(f"Verified window {result}." if undo_state else f"Verified window #{data['id']} {result}.")
                else:
                    print(MESSAGES.get(result, MESSAGES["stateUnknown"]))
                return
            if status == "layoutPreview" and data["command"] in ("place", "undo"):
                action = ("Undo last placement" if data["command"] == "undo" else
                          f"Place #{data['id']} on {data['display']} ({data['mode']})")
                if response.get("minimizeLast"):
                    action = "Undo → restore previous size and position, then minimize"
                if response.get("restoreFirst"):
                    action = f"Restore and maximize #{data['id']}"
                if response.get("destination"):
                    action += " → " + clean(response["destination"])
                print(f"{action} · {clean(response['name'])}")
                print(f"{clean(response['before'])} → {clean(response['after'])}")
                try:
                    yes = input("Apply once within 60 seconds? [y/N] ").strip().casefold() in ("y", "yes")
                except (KeyboardInterrupt, EOFError):
                    yes = False
                if not yes:
                    self.call(dict(command="cancel"))
                    print("Cancelled. No layout change requested.")
                    return
                result = self.call(dict(command="applyLayout"))
                if result["status"] == "minimized" and response.get("minimizeLast"):
                    print("Verified original frame and minimized state.")
                elif result["status"] == "placed":
                    print("Verified placement at " + clean(result["geometry"]))
                elif result["status"] == "partial":
                    print("Window changed but missed the requested frame. Actual " +
                          clean(result["geometry"]) + ". Use /undo to restore it.")
                else:
                    print(MESSAGES.get(result["status"], MESSAGES["layoutUnknown"]))
                return
            if status == "listed":
                print("Launcher window numbers are separate from inventory IDs.")
                if response.get("skipped"):
                    print(f"Could not inspect {response['skipped']} app(s). Showing available windows.")
                    for issue in response.get("issues", []):
                        print(f"  {clean(issue['name'])} · {clean(issue['reason'])}")
                if not response["windows"]:
                    print("No standard windows reported.")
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
            print("Window helper stopped. Undo history was cleared. Check /windows before retrying.")
