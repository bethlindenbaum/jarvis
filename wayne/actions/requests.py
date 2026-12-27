"""Recognize a narrow set of direct requests for the fictional Falcon project."""
from enum import Enum
import re

from personality import ASSISTANT_NAME
from .fixtures import FILES

_OTHER_VERBS = "delete|remove|edit|write|rename|move|run|execute"
_REQUEST = re.compile(
    rf"(?:(?:hey\s+)?{re.escape(ASSISTANT_NAME)}[, ]+)?"
    r"(?:(?:can|could|would) you )?(?:please )?"
    rf"(?P<verb>read|open|show|display|{_OTHER_VERBS}) (?:me )?"
    r"(?:the )?(?:contents of (?:the )?)?(?P<subject>.+)", re.I
)
_FILE = r"(alu(?:\.py)?|readme(?:\.md)?)(?: file)?"
_PROJECT = r"(?:(?:my|the) )?(?:simulated )?falcon(?: project)?"
_NAMED = (
    re.compile(rf"{_PROJECT}(?:'s)? {_FILE}", re.I),
    re.compile(rf"{_FILE} (?:in|from|of) {_PROJECT}", re.I),
)


class Notice(Enum):
    CLARIFY = "clarify"
    UNSUPPORTED = "unsupported"


def read_request(text: str) -> str | Notice | None:
    """Return a simulated target, a local notice, or None for ordinary chat."""
    if text.startswith("/") or "\n" in text:
        return None
    match = _REQUEST.fullmatch(" ".join(text.split()))
    if not match:
        return None
    subject = re.sub(r"[?!.]$", "", match["subject"])
    subject = re.sub(r",? please$", "", subject, flags=re.I)
    subject = subject.replace("’", "'")
    if not re.search(r"\bfalcon\b", subject, re.I):
        return None
    if not re.search(r"\bfalcon/|\b(?:alu|readme|files?|project)\b", subject, re.I):
        return None
    if match["verb"].casefold() not in {"read", "open", "show", "display"}:
        return Notice.UNSUPPORTED
    if re.search(rf"\b(?:and|then)\s+(?:then\s+)?(?:{_OTHER_VERBS})\b",
                 subject, re.I):
        return Notice.UNSUPPORTED
    if subject in FILES:
        return subject
    for pattern in _NAMED:
        named = pattern.fullmatch(subject)
        if named:
            name = named[1].casefold().split(".")[0]
            matches = [path for path in FILES
                       if path.rsplit("/", 1)[-1].split(".")[0].casefold() == name]
            return matches[0] if len(matches) == 1 else Notice.CLARIFY
    return Notice.CLARIFY
