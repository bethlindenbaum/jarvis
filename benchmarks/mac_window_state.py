"""Opt-in live TextEdit state check. Leave the original layout intact."""
import argparse
import time
from wayne.desktop.focus import Focus


def run():
    helper = Focus()
    try:
        def send(command, **fields):
            return helper.call(dict(command=command, **fields))

        def listing():
            return send("list", name="TextEdit")["windows"]

        rows = listing()
        row = next((r for r in rows if r["minimized"] is False), None)
        if not row:
            raise RuntimeError("No open TextEdit window")
        ref = dict(id=row["id"])
        def check(action, expected):
            status = send(action, **ref)["status"]
            print(action, status)
            if status != expected:
                raise RuntimeError(status)

        check("restore", "alreadyRestored")
        check("minimize", "statePreview")
        send("cancel")
        if send("applyState")["status"] != "changed":
            raise RuntimeError("Cancellation failed")
        check("minimize", "statePreview")
        try:
            if send("applyState")["status"] != "minimized":
                raise RuntimeError("Minimize unverified")
            time.sleep(0.7)
            if send("applyState")["status"] != "changed":
                raise RuntimeError("Replayed approval")
            check("minimize", "alreadyMinimized")
            if not any(r["minimized"] for r in rows):
                minimized = [r for r in listing() if r["minimized"]]
                if len(minimized) != 1:
                    raise RuntimeError("Minimized window missing from fresh listing")
                ref = dict(id=minimized[0]["id"])
        finally:
            time.sleep(0.5)
            reply = send("restore", **ref)
            if reply["status"] == "statePreview":
                reply = send("applyState")
            print("Restore", reply["status"])
            if reply["status"] not in ("restored", "alreadyRestored"):
                raise RuntimeError("Check TextEdit manually")
        time.sleep(0.7)
        def states(items):
            return sorted((r["geometry"], r["minimized"]) for r in items)
        if states(rows) != states(listing()):
            raise RuntimeError("Window state changed")
        print("Original TextEdit frames and minimized states verified")
    finally:
        helper.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    run()
