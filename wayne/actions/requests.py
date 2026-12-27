"""Recognize a narrow set of direct requests for the fictional Falcon project."""
import re

from personality import ASSISTANT_NAME
from .fixtures import FILES

_REQUEST = re.compile(
    rf"(?:(?:hey\s+)?{re.escape(ASSISTANT_NAME)}[, ]+)?"
    r"(?:(?:can|could|would) you )?(?:please )?"
    r"(?:read|open|show|display) (?:me )?"
    r"(?:the )?(?:contents of (?:the )?)?(.+)", re.I
)
_FILE = r"(alu(?:\.py)?|readme(?:\.md)?)(?: file)?"
_PROJECT = r"(?:(?:my|the) )?(?:simulated )?falcon(?: project)?"
_NAMED = (
    re.compile(rf"{_PROJECT}(?:'s)? {_FILE}", re.I),
    re.compile(rf"{_FILE} (?:in|from|of) {_PROJECT}", re.I),
)


def read_request(text: str) -> str | None:
    """Return a canonical target, empty string for clarification, or None for chat."""
    if text.startswith("/") or "\n" in text:
        return None
    match = _REQUEST.fullmatch(" ".join(text.split()))
    if not match:
        return None
    subject = re.sub(r"[?!.]$", "", match[1])
    subject = re.sub(r",? please$", "", subject, flags=re.I)
    subject = subject.replace("’", "'")
    if not re.search(r"\bfalcon\b", subject, re.I):
        return None
    if subject in FILES:
        return subject
    for pattern in _NAMED:
        named = pattern.fullmatch(subject)
        if named:
            name = named[1].casefold().split(".")[0]
            matches = [path for path in FILES
                       if path.rsplit("/", 1)[-1].split(".")[0].casefold() == name]
            return matches[0] if len(matches) == 1 else ""
    if re.search(r"\bfalcon/|\b(?:alu|readme|files?|project)\b", subject, re.I):
        return ""
    return None
