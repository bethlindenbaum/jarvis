"""Check focus on two existing Safari windows. No new windows or tab changes."""
import argparse
from wayne.desktop.focus import Focus


def check():
    session = Focus()
    try:
        def call(command, **kwargs):
            return session.call(dict(command=command, **kwargs))
        listing = call("list", name="Safari")
        rows = listing.get("windows", [])
        if len(rows) != 2 or any(w["minimized"] is not False for w in rows):
            print("Need two existing non-minimized Safari windows.")
            return
        for row in rows:
            result = call("select", id=row["id"])
            if result["status"] == "already":
                continue
            if result["status"] != "preview" or call("apply")["status"] != "verified":
                raise RuntimeError("Window switch not verified")
            print("Exact window focus verified")
        if call("back")["status"] == "preview":
            print("Return:", call("apply")["status"])
        if len(call("list", name="Safari")["windows"]) != 2:
            raise RuntimeError("Window count changed")
    finally:
        session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True)
    parser.parse_args()
    check()
