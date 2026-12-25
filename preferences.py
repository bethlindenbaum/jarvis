"""Session-only evidence for direct questions about favorite things."""
import re
from difflib import SequenceMatcher


def _favorite(match):
    word = match[1].casefold()
    # Correct the intent word only. Never autocorrect a topic or a value.
    if word == "fav" or any(
        sorted(word) == sorted(spelling) or
        SequenceMatcher(None, word, spelling).ratio() >= 0.85
        for spelling in ("favorite", "favourite")
    ):
        return "my favorite "
    return match[0]


def _topic(text):
    return re.sub(r"\bcolour\b", "color", text.casefold())


TOPIC = r"my favorite (?P<topic>[\w -]{1,40}?)"
QUESTION = re.compile(
    r"(?:(?:what(?:'s| is| was)|(?:do|did) you (?:know|remember)|"
    r"(?:can you )?(?:tell|remind) me|i told you) (?:what )?)"
    + TOPIC + r"(?: is)?(?: now| again)?", re.I
)
STATEMENT = re.compile(
    r"(?:correction:\s*|actually,?\s*|i told you (?:that )?)?" + TOPIC +
    r" (?:is|was changed to) (?:now |just )?(?P<value>.+)", re.I
)
FOLLOWUP = re.compile(
    r"(?:(?:i told you )?(?:it is|it's|that is|that's) |actually,? (?:it's |it is )?)"
    r"(?:just |now )?(?P<value>.+)", re.I
)


def _query(text):
    # A lead-in can precede the question, but a guess like "is it blue?"
    # must never turn into a topic named "color is blue".
    clause = text.rsplit(",", 1)[-1].strip().rstrip("?!")
    match = QUESTION.fullmatch(clause)
    if not match or re.search(r"\b(is|was|and|or)\b", match["topic"], re.I):
        return None
    return _topic(match["topic"])


class Preferences:
    def __init__(self):
        self.facts = {}
        self.pending = None

    def copy(self):
        other = Preferences()
        other.facts = self.facts.copy()
        other.pending = self.pending
        return other

    def observe(self, text):
        """Only the next user turn can answer a pending question."""
        pending, self.pending = self.pending, None
        text = " ".join(text.replace("’", "'").split())
        clauses = re.split(r"(?<=[.!?;])\s+", text)
        for index, raw in enumerate(clauses):
            clause = re.sub(r"\bmy (\w+) ", _favorite, raw.rstrip(".!;"), count=1, flags=re.I)
            topic = _query(clause)
            if topic:
                pending = topic
                if index == len(clauses) - 1:
                    self.pending = topic
                    return topic
                continue

            fact = STATEMENT.fullmatch(clause)
            if fact:
                topic = _topic(fact["topic"])
            elif pending:
                fact = FOLLOWUP.fullmatch(clause)
                topic = pending
            pending = None
            if not fact or "?" in clause:
                continue
            value = fact["value"].strip()
            if re.match(r"(?:maybe|probably|possibly|not|unknown|i think|i don't know)\b", value, re.I):
                continue
            self.facts[topic] = value
        return None
