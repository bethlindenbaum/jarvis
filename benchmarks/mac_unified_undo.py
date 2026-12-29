"""Opt-in TextEdit undo test using a second helper for independent resizing."""
import argparse
import time
from wayne.desktop.focus import Focus


def run():
    main, independent = Focus(), Focus()

    def send(command, helper=main, **fields):
        return helper.call(dict(command=command, **fields))

    def rows(helper=main):
        return send("list", helper, name="TextEdit")["windows"]

    def expect(reply, expected):
        if reply["status"] != expected:
            raise RuntimeError(f"Expected {expected}, got {reply['status']}")

    original = rows()
    selected = next(r for r in original if r["minimized"] is False)
    ref = dict(id=selected["id"])

    def state(action):
        expect(send(action, **ref), "statePreview")
        expect(send("applyState"), action + "d")
        time.sleep(0.6)

    def undo_state(action):
        preview = send("undo")
        expect(preview, "undoStatePreview")
        if preview["action"] != action:
            raise RuntimeError("Wrong inverse")
        expect(send("applyState"), action + "d")
        time.sleep(0.6)

    def current():
        return next(r for r in rows() if r["id"] == ref["id"])

    try:
        state("minimize")
        expect(send("undo"), "undoStatePreview")
        send("cancel")
        expect(send("applyState"), "changed")
        state("restore")
        undo_state("minimize")
        undo_state("restore")
        expect(send("undo"), "emptyUndo")
        print("State inverses, cancel and replay passed")
        state("minimize")
        preview = send("place", **ref, display="current", mode="fill")
        expect(preview, "layoutPreview")
        expect(send("applyLayout"), "placed")
        time.sleep(0.6)
        expect(send("undo"), "layoutPreview")
        expect(send("applyLayout"), "minimized")
        time.sleep(0.6)
        undo_state("restore")
        print("Combined undo passed")
        expect(send("place", **ref, display="current", mode="fill"), "layoutPreview")
        expect(send("applyLayout"), "placed")
        time.sleep(0.6)
        matches = [r for r in rows(independent) if r["geometry"] == current()["geometry"]]
        if len(matches) != 1:
            raise RuntimeError("Cannot uniquely identify the independent resize target")
        expect(send("place", independent, id=matches[0]["id"], display="current", mode="left"), "layoutPreview")
        expect(send("applyLayout", independent), "placed")
        resized = current()["geometry"]
        state("minimize")
        undo_state("restore")
        if current()["geometry"] != resized:
            raise RuntimeError("Independent frame lost")
        expect(send("undo"), "undoChanged")
        print("Independent resize preserved and stale undo blocked")
    finally:
        if current()["minimized"]:
            state("restore")
        for helper in (independent, main):
            if send("undo", helper)["status"] == "layoutPreview":
                print("Cleanup", send("applyLayout", helper)["status"])
        final = rows()
        main.close()
        independent.close()
        def snapshot(items):
            return {r["id"]: (r["geometry"], r["minimized"]) for r in items}
        if snapshot(final) != snapshot(original):
            raise RuntimeError("Check TextEdit layout")
        print("Original TextEdit frames and states verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    run()
