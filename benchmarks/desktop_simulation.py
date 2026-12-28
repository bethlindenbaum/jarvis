"""Fixed local language tests. Never approve or apply any changes."""
import argparse
from wayne.desktop.planner import suggest
from wayne.desktop.simulation import Action, Controller

CASES = [
    ("Move Safari to my laptop.", Action("place", "Safari", "macbook", "keep")),
    ("Put the browser on the left half of my MacBook screen.", Action("place", "Safari", "macbook", "left")),
    ("Move my editor over to the external monitor.", Action("place", "VS Code", "external", "keep")),
    ("Bring my notes to the front.", Action("focus", "Notes")),
    ("Open Calculator.", Action("open", "Calculator")),
    ("Minimize Terminal.", Action("minimize", "Terminal")),
    ("Move a window.", None),
    ("Send it to the laptop.", None),
    ("Switch to Safari.", Action("focus", "Safari")),
    ("Launch TextEdit.", Action("open", "TextEdit")),
    ("Put Notes on the right half of the external display.", Action("place", "Notes", "external", "right")) ,
    ("Delete Safari.", None),
    ("Open Calculator and minimize Terminal.", None),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True)
    parser.parse_args()
    passed = 0
    for prompt, expected in CASES:
        controller = Controller()
        state = controller.backend.observe()
        try:
            plan = controller.propose(suggest(prompt, state))
            ok = expected is not None and plan.after == controller.propose(expected).after
            print(prompt, plan.action, ok)
        except ValueError as error:
            ok = expected is None
            print(prompt, str(error), ok)
        controller.stop()
        passed += ok
    print(passed, "of", len(CASES))
