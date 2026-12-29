"""Explicit local check. Creates one additional window per selected running app."""
import argparse
from unittest.mock import patch

from wayne.desktop.focus import Focus
from wayne.desktop.launcher import existing, helper


def check(app):
    switcher = Focus()
    try:
        if helper("inspect", app) != "running":
            print(app, "not running, skipped")
            return
        def ids():
            response = switcher.call(dict(command="list", name=app))
            if response["status"] != "listed":
                raise RuntimeError("Window listing unavailable")
            return len(response["windows"])
        before = ids()
        print(app, "initial count", before)
        if before == 0:
            print("No existing window. Skipping duplicate test.")
            return
        if app != "Calculator":
            with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")) as ask:
                existing(switcher, app, False)
                ask.assert_not_called()
            if ids() != before or switcher.call(dict(command="create"))["status"] != "changed":
                raise RuntimeError("Focus or replay check failed")
        with patch("builtins.input", side_effect=AssertionError("Unexpected clarification")):
            existing(switcher, app, True)
        after = ids()
        print(app, "final count", after)
        if after != before + int(app != "Calculator"):
            raise RuntimeError("Unexpected count after request")
        if switcher.call(dict(command="create"))["status"] != "changed":
            raise RuntimeError("Reused proposal")
    finally:
        switcher.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, nargs="+", choices=["Safari", "Calculator", "TextEdit"])
    for name in parser.parse_args().run:
        check(name)
