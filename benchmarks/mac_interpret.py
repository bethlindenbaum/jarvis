"""Local model only. Synthetic phrases, no macOS helper or window operations."""
from wayne.desktop.interpret import suggest

CASES = [
    ("Could Safari take the left half of my laptop screen?", ("Safari", "macbook", "left")),
    ("I'd like TextEdit over on my secondary display.", ("TextEdit", "external", "keep")),
    ("Can #2 occupy the entire current display?", (2, "current", "fill")),
    ("Is Safari running on the external monitor?", None),
    ("Would you explain how to move Safari to the external monitor?", None),
    ("Leave Safari on the laptop.", None),
    ("Send Safari to my laptop, close it.", None),
    ("Shift Safari to my other monitor without resizing it.", ("Safari", "other", "keep")),
    ("Could you slide Safari over to my other monitor?", ("Safari", "other", "keep")),
    ("I'd like VS Code taking up the left half of my external screen.", ("Visual Studio Code", "external", "left")),
    ("Bring TextEdit across to the laptop for me.", ("TextEdit", "macbook", "keep")),
    ("Give Safari the right half of the current display.", ("Safari", "current", "right")),
    ("Have #3 fill the external display.", (3, "external", "fill")),
    ("Can you get Safari onto my built-in screen please?", ("Safari", "macbook", "keep")),
    ("Move it to the other monitor.", None),
    ("What is an external monitor?", None),
    ("Don't move Safari to my laptop.", None),
    ("Move Safari and close Mail on the external screen.", None),
    ("Move Safari somewhere.", None),
    ("Could you slide Safari to my MacBook or external display?", None),
]


def run():
    failures = 0
    for text, expected in CASES:
        try:
            p = suggest(text)
        except ValueError:
            p = None
        actual = (p.get("name", p.get("id")), p["display"], p["mode"]) if p else None
        print("PASS" if actual == expected else "MISS", text, actual)
        failures += actual != expected
    return failures


if __name__ == "__main__":
    raise SystemExit(run())
