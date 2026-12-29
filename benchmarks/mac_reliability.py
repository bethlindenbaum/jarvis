"""Read-only real Mac selection and restart checks. Never send an apply command."""
import argparse
from wayne.desktop.focus import Focus


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def run():
    f = Focus()
    try:
        def listing(name=None):
            reply = f.call(dict(command="list", **({"name": name} if name else {})))
            check(reply["status"] == "listed", "Listing unavailable")
            return reply

        first = listing()
        print("Windows", len(first["windows"]), "skipped", first["skipped"])
        check(first["skipped"] == len(first["issues"]), "Missing diagnostic")
        for issue in first["issues"]:
            print("Skipped:", issue["name"], issue["reason"])
        def ids(rows):
            return {row["id"] for row in rows}
        initial = ids(first["windows"])
        for app in ("Safari", "TextEdit", "Visual Studio Code"):
            reply = f.call(dict(command="list", name=app))
            if reply["status"] == "missing":
                print(app, "not running")
                continue
            check(reply["status"] == "listed", "App inspection failed")
            subset = ids(reply["windows"])
            check(subset <= initial, "Filtered lookup changed an ID")
            for _ in range(5):
                check(ids(listing(app)["windows"]) == subset, "ID drift")
            print(app, len(subset), "windows stable")
        text = listing("TextEdit")["windows"]
        number = next(row["id"] for row in text if row["minimized"] is False)
        query = dict(command="place", id=number, display="current", mode="left")
        if f.call(query)["status"] == "same":
            query["mode"] = "right"
        check(f.call(query)["status"] == "layoutPreview", "Preview unavailable")
        f.close()
        fresh = ids(listing()["windows"])
        check(fresh and not fresh.intersection(initial), "Restart recycled IDs")
        check(f.call(query)["status"] == "changed", "Stale ID accepted")
        check(f.call(dict(command="undo"))["status"] == "emptyUndo", "History survived restart")
        print("Interrupted preview, fresh IDs, stale selection and empty undo verified")
    finally:
        f.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    run()
