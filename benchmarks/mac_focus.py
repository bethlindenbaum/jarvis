"""Explicit live Safari focus and return check. No launch or window creation."""
import argparse
from wayne.desktop.focus import Focus


def check():
    helper = Focus()
    try:
        def call(command, **params):
            result = helper.call(dict(command=command, **params))
            print(command, result["status"], flush=True)
            return result
        call("list", name="Safari")
        if call("app", name="Safari")["status"] != "preview":
            return
        if call("cancel")["status"] != "cancelled" or call("apply")["status"] != "changed":
            raise RuntimeError("Cancellation failed")
        if call("app", name="Safari")["status"] != "preview":
            return
        if call("apply")["status"] != "verified":
            raise RuntimeError("Could not verify activation")
        if call("back")["status"] == "preview":
            if call("apply")["status"] != "verified":
                raise RuntimeError("Could not verify return")
    finally:
        helper.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True)
    parser.parse_args()
    check()
