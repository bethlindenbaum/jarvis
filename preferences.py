"""Session-only evidence for direct questions about favorite things."""
import re

TOPIC = r"my (?:favou?rite|favrotie) (?P<topic>[\w -]{1,40}?)"
QUESTION = re.compile(
    r"(?:(?:what(?:'s| is| was)|do you (?:know|remember)|tell me) "
    + TOPIC + r"(?: now| again)?)", re.I
)
STATEMENT = re.compile(
    r"(?:correction:\s*|actually,?\s*|i told you (?:that )?)?" + TOPIC +
    r" (?:is|was changed to) (?:now |just )?(?P<value>[^?!.;]+)", re.I
)
FOLLOWUP = re.compile(
    r"(?:i told you |actually,?\s*)?(?:it is |it's |that's |it was )?(?:just |now )?([^?!.;]+)", re.I
)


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
        """Learn from explicit user statements only. Return the queried topic, if any."""
        pending, self.pending = self.pending, None
        text = text.replace("’", "'").strip()
        query = QUESTION.fullmatch(text.rstrip("?.!"))
        if query:
            topic = query["topic"].lower()
            self.pending = topic
            return topic

        for sentence in re.split(r"[.!;]\s*", text):
            fact = STATEMENT.fullmatch(sentence.strip())
            if fact:
                self.facts[fact["topic"].lower()] = fact["value"].strip()
            elif pending and re.match(r"^(?:i told you it is |it is |it's |actually,? )", sentence, re.I):
                followup = FOLLOWUP.fullmatch(sentence)
                if followup:
                    self.facts[pending] = followup[1].strip()
            pending = None
