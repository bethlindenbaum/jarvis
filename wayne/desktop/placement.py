"""Local placement phrases. Resolve names to live launcher IDs before preview."""
import re

from .inventory import clean

# Separate targets, layouts and destinations so new combinations need no examples.
TARGET = r"(?P<target>#[1-9][0-9]{0,7}|[\w.+-]+(?: [\w.+-]+){0,7}?)"
SCREEN = r"(?:(?:my|the) )?(?P<screen>external|other|current|macbook|laptop|built-in)(?: (?:monitor|display|screen))?"
HALF = r"(?:the )?(?P<half>left|right) (?:half|side)"
PLACE = re.compile(
    rf"(?P<verb>move|put|place|send|tile|center|maximize) (?:the )?{TARGET}(?: window)? "
    rf"(?:on|to|onto|into) (?:{HALF} of )?{SCREEN}", re.I)
FILL = re.compile(rf"(?:make )?{TARGET} fill {SCREEN}", re.I)
ALIASES = {"vs code": "Visual Studio Code", "vscode": "Visual Studio Code",
           "text edit": "TextEdit", "browser": "Safari"}


def parse(text):
    if not text.isprintable() or len(text) > 180:
        return None
    phrase = re.sub(r"^(?:wayne,? )?(?:(?:can|could|would) you )?(?:please )?", "",
                    " ".join(text.split()).rstrip(".!?"), flags=re.I)
    if phrase.casefold() in ("undo", "undo that", "undo the last move", "move that window back"):
        return dict(command="undo")
    state = re.fullmatch(rf"/?(?P<verb>minimize|restore|maximize) (?:the )?{TARGET}(?: window)?", phrase, re.I)
    match = PLACE.fullmatch(phrase) or FILL.fullmatch(phrase) or state
    if not match:
        return None
    fields = match.groupdict()
    target = fields["target"]
    if re.search(r"\b(and|then|or|close|delete|quit|all|both|another|new|not)\b", target, re.I):
        return None
    verb = (fields.get("verb") or "fill").lower()
    if match is state:
        if re.search(r"\b(on|to|onto|into|of|monitor|screen|display)\b", target, re.I):
            return None
        ref = (dict(id=int(target[1:])) if target.startswith("#") else
               dict(name=ALIASES.get(target.casefold(), target)))
        if verb == "maximize":
            return dict(command="place", display="current", mode="fill", **ref)
        return dict(command=verb, **ref)
    half = (fields.get("half") or "").lower()
    if (half and verb in ("maximize", "center")) or (verb == "tile" and not half):
        return None
    screen = fields["screen"].lower()
    display = "macbook" if screen in ("built-in", "laptop") else screen
    mode = half or ("fill" if verb in ("maximize", "fill") else "keep")
    result = dict(command="place", display=display, mode=mode)
    if target.startswith("#"):
        result["id"] = int(target[1:])
    else:
        result["name"] = ALIASES.get(target.casefold(), target)
    return result


def resolve(helper, data, messages):
    if "name" not in data:
        return data
    response = helper.call(dict(command="list", name=data["name"]))
    if response["status"] != "listed":
        print(messages.get(response["status"], "Window lookup failed."))
        return None
    rows = response["windows"]
    if not rows:
        print("No standard window found. Open one first.")
        return None
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows) or any(type(i) is not int or i < 1 for i in ids):
        raise ValueError
    if len(rows) == 1:
        chosen = rows[0]["id"]
    else:
        for row in rows:
            state = "minimized" if row["minimized"] else "focused" if row["focused"] else "open"
            print(f"#{row['id']} {clean(row['name'])} · {clean(row['geometry'])} · {state}")
        try:
            answer = input("Which window? Enter its number or press Enter to cancel. ").strip()
        except (KeyboardInterrupt, EOFError):
            answer = ""
        if not re.fullmatch(r"#?[1-9][0-9]{0,7}", answer) or int(answer.lstrip("#")) not in ids:
            print("Cancelled. No window selected.")
            return None
        chosen = int(answer.lstrip("#"))
    return dict({k: v for k, v in data.items() if k != "name"}, id=chosen)
