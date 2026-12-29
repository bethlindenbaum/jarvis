"""Opt-in restoration test. The fixture restores the same window on pipe closure."""
import argparse
from pathlib import Path
import subprocess
from wayne.desktop.focus import Focus


def check():
    helper = Focus()
    try:
        listing = helper.call(dict(command="list", name="Safari"))
        rows = listing.get("windows", [])
        if len(rows) != 1 or rows[0]["minimized"] is not False:
            print("No unique test target.")
            return
        target = dict(command="select", id=rows[0]["id"])
        if helper.call(target)["status"] != "preview":
            print("No test preview.")
            return
        with subprocess.Popen(["/usr/bin/swift", str(Path(__file__).with_name("minimize_safari.swift"))],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as fixture:
            fixture.stdin.write("minimize-once\n")
            fixture.stdin.flush()
            if fixture.stdout.readline().strip() != "ready":
                raise RuntimeError("Fixture unavailable")
            stale = helper.call(dict(command="apply"))["status"]
            print("Prior approval:", stale)
            if stale != "changed":
                raise RuntimeError("Expected stale state rejection")
            response = helper.call(target)
            if response["status"] != "preview" or response["minimized"] is not True:
                raise RuntimeError("No verified minimized target")
            status = helper.call(dict(command="apply"))["status"]
            print("Restore and focus:", status)
            if status == "verified" and helper.call(dict(command="back"))["status"] == "preview":
                print("Previous target:", helper.call(dict(command="apply"))["status"])
    finally:
        helper.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True)
    parser.parse_args()
    check()
