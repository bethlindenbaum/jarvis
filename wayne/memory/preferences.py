"""Recognize user preferences and explicit memory corrections."""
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
    r"(?:i told you )?(?:it is|it's|that is|that's) (?:just |now )?(?P<value>.+)", re.I
)
CORRECT_FOLLOWUP = re.compile(
    r"(?:(?:actually|wait),? (?:no,? )?|no,? |i(?:'ve| have) changed my mind[.,]? )"
    r"(?:it is|it's|that is|that's|i meant) (?:just |now )?(?P<value>.+)", re.I
)


def _query(text):
    # A lead-in can precede the question, but a guess like "is it blue?"
    # must never turn into a topic named "color is blue".
    clause = text.rstrip(" ?!.,;").rsplit(",", 1)[-1].strip().lstrip("\\").strip()
    match = QUESTION.fullmatch(clause)
    if not match or re.search(r"\b(is|was|and|or)\b", match["topic"], re.I):
        return None
    return _topic(match["topic"])


def ownership_question(text):
    """Recognize reverse lookups without treating the proposed value as evidence."""
    text = " ".join(text.replace("’", "'").split()).rstrip(" ?!.,;")
    match = re.fullmatch(
        r"(?:whose|who's|whos) favou?rite ([\w -]{1,40}?) is (.+)", text, re.I
    )
    if match:
        return _topic(match[1]), match[2].casefold()
    return None


class Preferences:
    def __init__(self):
        self.facts = {}
        self.pending = None
        self.correction = None

    def copy(self):
        other = Preferences()
        other.facts = self.facts.copy()
        other.pending = self.pending
        return other

    def observe(self, text):
        """Only the next user turn can answer a pending question."""
        pending, self.pending = self.pending, None
        text = " ".join(text.replace("’", "'").split())
        self.correction = None
        if pending:
            match = CORRECT_FOLLOWUP.fullmatch(text.rstrip(".!"))
            if match:
                # Validate the new value once for both session and durable memory.
                self.correction = explicit_memory(f"my favorite {pending} is {match['value']}")
                if self.correction:
                    self.facts[pending] = self.correction[2]
                return None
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
            if UNCERTAIN.search(value):
                continue
            self.facts[topic] = value
        return None


UNCERTAIN = re.compile(
    r"\b(?:maybe|probably|possibly|perhaps|not|unknown|unsure|think|guess|"
    r"might|could|or|but|if|don't|never|isn't|wasn't|right)\b", re.I
)
CORRECTION_PREFIX = re.compile(r"^(?:actually\b,?|correction:)\s+", re.I)


def tentative_statement(text, pending):
    """Keep tentative declarations out of both confirmed facts and summaries."""
    text = " ".join(text.replace("’", "'").split()).rstrip(".!")
    if not UNCERTAIN.search(text) or "?" in text:
        return False
    text = CORRECTION_PREFIX.sub("", text)
    subject = r"my (?:(?:fav|favou?rite) [\w -]+|(?:current )?project)"
    if pending:
        subject = rf"(?:{subject}|it|that)"
    return bool(re.fullmatch(
        rf"(?:(?:i (?:think|guess)|maybe|perhaps|possibly|probably),? )*"
        rf"{subject}(?: is |'s | might be | could be ).+", text, re.I
    ))


def is_correction(text):
    """Only used after validating the whole message as an explicit fact."""
    text = " ".join(text.split())
    return bool(CORRECTION_PREFIX.match(text) or
                re.search(r"\b(?:was changed to|is now)\s+", text, re.I))


def explicit_memory(text):
    """Only persist a single, self-contained first-person statement."""
    text = " ".join(text.replace("’", "'").split()).rstrip(".!")
    text = CORRECTION_PREFIX.sub("", text)
    if not re.fullmatch(r"[\w '+#-]{1,160}", text):
        return None
    if UNCERTAIN.search(text) or re.search(r"\b(?:and|password|passcode|secret|token|api key)\b", text, re.I):
        return None

    favorite = STATEMENT.fullmatch(re.sub(r"^my (?:fav|favourite) ", "my favorite ",
                                          text, flags=re.I))
    if favorite:
        category = "preference"
        key = "favorite_" + _topic(favorite["topic"]).replace(" ", "_")
        value = favorite["value"]
    else:
        project = re.fullmatch(r"my (?:current )?project is (?:now )?(?:called |named )?(.+)", text, re.I)
        if not project:
            return None
        category, key, value = "project", "current_project", project[1]
    if not value[0].isalnum() or len(value.split()) > 10:
        return None
    return category, key, value
