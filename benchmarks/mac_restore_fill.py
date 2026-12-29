"""Opt-in Safari minimize, relist, maximize and return to original state."""
import argparse
import time
from wayne.desktop.focus import Focus, request


def run():
    helper = Focus()
    try:
        def send(command, **fields):
            return helper.call(dict(command=command, **fields))

        def listing(text="/windows Safari"):
            return helper.call(request(text))["windows"]

        original = listing()
        if not original:
            raise RuntimeError("No Safari window")
        row = original[0]
        number = row["id"]
        def state(action):
            result = send(action, id=number)
            if result["status"] == "statePreview":
                result = send("applyState")
            print(action, result["status"])
            time.sleep(0.7)
            return result["status"]

        def snapshot(rows):
            return {r["id"]: (r["geometry"], r["minimized"]) for r in rows}

        try:
            if not row["minimized"] and state("minimize") != "minimized":
                raise RuntimeError("Minimize failed")
            expected = snapshot(original)
            expected[number] = (row["geometry"], True)
            for query in ("/windows Safari", "/windows", "/windows Safari"):
                items = snapshot(listing(query))
                if not all(items.get(i) == value for i, value in expected.items()):
                    raise RuntimeError("Window IDs or states changed")
            print("Stable IDs verified across filtered and global listings")
            command = request(f"/maximize #{number}")
            preview = helper.call(command)
            if not preview.get("restoreFirst"):
                raise RuntimeError(preview["status"])
            send("cancel")
            if send("applyLayout")["status"] != "changed" or snapshot(listing()) != expected:
                raise RuntimeError("Cancellation failed")
            if helper.call(command) != preview:
                raise RuntimeError("Preview changed")
            result = send("applyLayout")
            print("Restore and maximize", result["status"])
            if result["status"] != "placed":
                raise RuntimeError("Maximize unverified")
        finally:
            undo = send("undo")
            if undo["status"] == "layoutPreview" and undo["after"] == row["geometry"]:
                print("Undo", send("applyLayout")["status"])
            state("minimize" if row["minimized"] else "restore")
            if snapshot(listing()) != snapshot(original):
                raise RuntimeError("Check Safari layout")
            print("Original Safari frames and states verified")
    finally:
        helper.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    run()
