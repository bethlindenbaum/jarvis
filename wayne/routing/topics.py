"""Local trial cues. A return can only select a topic already held in memory."""
import re

_ASIDE = re.compile(r"^(?:quick detour|brief detour|quick aside|side question|"
                    r"by the way|on a side note)\b")
_RESET = re.compile(r"^(?:new (?:topic|question|subject)|different (?:subject|topic)|"
                    r"switching gears|unrelated|never mind|forget that|start over)\b")
_RETURN = re.compile(
    r"(?:^|[.!?]\s+)(?:(?:now|okay|ok|anyway|alright)[, ]+)?(?:let's |can we )?"
    r"(?:(?:where were we|where did we leave off|what were we (?:discussing|talking about)|"
    r"pick up where we left off|back to what we were discussing|(?:get |go )?back to it)"
    r"(?: again)?(?=$|[?!.,])"
    r"|(?:(?:go |get )?back to |resume |continue )(?:the |our |that )?"
    r"(?P<subject>[\w -]+))")
_GENERIC = re.compile(r"^(?:(?:previous|original|earlier|last) )?"
                      r"(?:lesson|topic|discussion|conversation|question|problem)\b")


def cues(text, paused):
    """Return (fresh start, aside, resume). Explicit resets take precedence."""
    text = " ".join(text.casefold().replace("’", "'").split())
    if _RESET.match(text):
        return True, False, False
    if _ASIDE.match(text):
        return False, True, False
    match = _RETURN.search(text) if paused else None
    if not match:
        return False, False, False
    subject = match["subject"]
    if not subject or _GENERIC.match(subject) or subject.startswith("original "):
        return False, False, True
    # Check the named subject against the user's own earlier wording.
    # An unrelated destination or title can also begin with “back to”.
    words = {word.rstrip("s") for item in paused[1] if item["role"] == "user"
             for word in re.findall(r"[\w-]+", item["content"].casefold())}
    first = subject.split()[0].rstrip("s")
    return False, False, len(first) >= 2 and first in words
