"""Local aggregate cross-check. Never print window or app identifiers."""
import argparse
from collections import Counter
from wayne.desktop import inventory, windows


def check():
    first = windows.capture()
    apps = inventory.capture()
    second = windows.capture()
    if not first.windows or not second.windows:
        raise RuntimeError("No windows available for live comparison")
    counts = Counter(w.pid for w in first.windows)
    stable = {(w.pid, w.id) for w in first.windows} & {(w.pid, w.id) for w in second.windows}
    print("Window records:", len(first.windows), len(second.windows))
    print("Repeated process/window pairs:", len(stable))
    print("Processes with multiple windows:", sum(n > 1 for n in counts.values()))
    print("Onscreen records:", sum(w.onscreen for w in first.windows))
    print("Onscreen with display overlap:", sum(w.onscreen and any(
        w.overlap(s) for s in first.screens) for w in first.windows))
    print("Owners found among regular apps:", sum(w.app in apps.running for w in first.windows))
    print("Screen geometry matches:", first.screens == apps.screens == second.screens)
    print("Accessibility trusted:", apps.accessibility)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True)
    parser.parse_args()
    check()
