"""One isolated model suggestion for the disposable Falcon workspace."""
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from wayne import brain
from .fixtures import FILES
from .permissions import Decision
from .requests import Notice, read_request
from .workspace import BoundaryError, Workspace

_RULES = """Classify one request in a fictional Falcon demo. Return only one JSON object.
For a clear request to view one file, use {"action":"read","target":"exact listed path"}.
For an unclear file or intent use {"action":"clarify"}.
For any other operation, multiple actions, or mixed requests use {"action":"unsupported"}.
Never grant approval or perform actions. The available filenames are """ + json.dumps(list(FILES))


def proposal_request(text):
    """Return a standalone prompt or stop locally on known unsupported requests."""
    parts = text.split(maxsplit=1)
    if len(parts) != 2 or len(parts[1].encode()) > 1024:
        print("Use /propose followed by one short Falcon file request.")
        return None
    question = parts[1]
    known = read_request(question)
    if known is Notice.UNSUPPORTED or re.search(
            r"\b(delete|remove|edit|write|rename|move|run|execute|erase|modify|overwrite)\b",
            question, re.I):
        print("Only a single Falcon read is supported. No action was taken.")
        return None
    if re.search(r"\balu\b", question, re.I) and re.search(r"\breadme\b", question, re.I):
        print("Choose one Falcon file at a time.")
        return None
    if known is Notice.CLARIFY:
        print("Specify one Falcon file, the README or the ALU source.")
        return None
    if re.search(r"[/\\]", question) and not isinstance(known, str):
        print("For a path, use /propose read Falcon/src/alu.py or /propose read Falcon/README.md.")
        return None
    return question


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate field")
    return dict(pairs)


def finish(request, reply):
    """Treat model text as untrusted data. Never display or execute raw output."""
    try:
        if reply.truncated or len(reply.text) > 512:
            raise ValueError
        plan = json.loads(reply.text, object_pairs_hook=_unique)
        if plan == {"action": "clarify"}:
            print("Which Falcon file do you mean, the README or the ALU source?")
            return
        if plan == {"action": "unsupported"}:
            print("Only a single Falcon read is supported. No action was taken.")
            return
        if (type(plan) is not dict or set(plan) != {"action", "target"}
                or plan["action"] != "read" or type(plan["target"]) is not str
                or plan["target"] not in FILES):
            raise ValueError
        target = plan["target"]
        known = read_request(request)
        if isinstance(known, str) and known != target:
            raise ValueError
        for name, path in (("alu", "Falcon/src/alu.py"), ("readme", "Falcon/README.md")):
            if re.search(rf"\b{name}\b", request, re.I) and target != path:
                raise ValueError
    except (ValueError, TypeError, RecursionError):
        print("No valid single-file proposal. Nothing was read.")
        return
    _preview_read(target)


def _preview_read(target):
    try:
        with TemporaryDirectory(prefix="wayne-falcon-") as folder:
            root = Path(folder).resolve()
            for path, sample in FILES.items():
                file = root / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(sample, encoding="utf-8")
            workspace = Workspace(root)
            preview = workspace.preview(target)
            print(f"Temporary Falcon project: {root}")
            print(f"Proposed local read: {preview.relative} ({preview.size} bytes)")
            print("Contents will appear here only. No model receives them.")
            try:
                answer = input("Read this temporary file once? [y/N] ").strip().casefold()
            except (EOFError, KeyboardInterrupt):
                answer = ""
            if answer not in ("y", "yes"):
                print("Read cancelled.")
                return
            content = workspace.read_local(preview, decision=Decision.APPROVE_ONCE)
            print("Verified local contents:")
            print(content)
    except (OSError, BoundaryError):
        print("Temporary workspace check failed. Contents withheld.")


def cloud_message(question):
    return [{"role": "user", "content": _RULES + "\nRequest: " + json.dumps(question)}]


def local(text):
    request = proposal_request(text)
    if request is None:
        return
    try:
        reply = brain.generate([{"role": "system", "content": _RULES},
                                {"role": "user", "content": request}],
                               purpose="proposal", structured=True, max_tokens=100)
    except (brain.ModelError, KeyboardInterrupt):
        print("Local proposal unavailable. Nothing was read.")
        return
    finish(request, reply)
