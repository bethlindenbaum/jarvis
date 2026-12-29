"""Opt-in live selection of one already-open Safari window without inspecting titles."""
import argparse
from wayne.desktop.focus import Focus


def check():
    helper = Focus()
    try:
        listing = helper.call(dict(command="list", name="Safari"))
        if listing["status"] != "listed":
            raise RuntimeError("Window access unavailable")
        rows = listing["windows"]
        if len(rows) != 1 or rows[0]["minimized"] is not False:
            print("No unique non-minimized test target. No change.")
            return
        select = dict(command="select", id=rows[0]["id"])
        result = helper.call(select)
        if result["status"] != "preview" or not result["specific"]:
            print("No switch needed or available:", result["status"])
            return
        if helper.call(dict(command="cancel"))["status"] != "cancelled":
            raise RuntimeError("Cancellation failed")
        print("Cancellation verified")
        if helper.call(select)["status"] != "preview":
            raise RuntimeError("Target changed")
        status = helper.call(dict(command="apply"))["status"]
        print("Specific Safari window:", status)
        if status == "verified":
            result = helper.call(dict(command="back"))
            if result["status"] == "preview":
                print("Previous target:", helper.call(dict(command="apply"))["status"])
            else:
                print("Previous target:", result["status"])
    finally:
        helper.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True)
    parser.parse_args()
    check()
