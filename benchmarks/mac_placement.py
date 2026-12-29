"""Exercise one existing TextEdit window and restore its original frame."""
import argparse

from wayne.desktop.focus import Focus


def run():
    helper = Focus()
    try:
        def send(command, **fields):
            return helper.call(dict(command=command, **fields))

        def listing():
            return send("list", name="TextEdit")["windows"]

        rows = listing()
        row = next((w for w in rows if w["minimized"] is False), None)
        if not row:
            raise RuntimeError("No visible TextEdit window")
        args = dict(id=row["id"], display="macbook", mode="left")
        plan = send("place", **args)
        if plan["status"] == "same":
            args["mode"] = "right"
            plan = send("place", **args)
        print(plan)
        if plan["status"] != "layoutPreview":
            raise RuntimeError("No usable preview")
        assert send("cancel")["status"] == "cancelled"
        assert send("applyLayout")["status"] == "changed"
        assert send("place", **args) == plan
        result = send("applyLayout")
        print(result)
        if result["status"] in ("placed", "partial"):
            undo = send("undo")
            print(undo)
            if undo.get("after") != row["geometry"]:
                raise RuntimeError("Unexpected restore target")
            restored = send("applyLayout")
            print("Restore", restored)
            assert restored["status"] == "placed" and restored["geometry"] == row["geometry"]
            assert send("applyLayout")["status"] == "changed"
            assert send("undo")["status"] == "emptyUndo"
        assert result["status"] == "placed"
        assert sorted(w["geometry"] for w in rows) == sorted(w["geometry"] for w in listing())
    finally:
        helper.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    run()
