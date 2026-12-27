"""One isolated engineering exercise. Never execute source or model output."""
import json
import operator
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from wayne import brain
from .permissions import Decision
from .workspace import BoundaryError, Workspace

_TARGET = "Falcon/src/alu.py"
_PREFIX = "def add8(a, b):\n    total = a + b\n    return total & 0xFF, int("
_DEMO = _PREFIX + "total >= 255)"
_TASK = """Review this temporary Falcon adder for unsigned 8-bit inputs.
Return only a JSON object with two fields. first_carry is the smallest sum
that sets carry in the CURRENT code. fix is the corrected carry comparison
using total, > or >=, and a decimal integer. Do not include other text."""


def _confirm(prompt):
    try:
        return input(prompt + " [y/N] ").strip().casefold() in ("y", "yes")
    except (KeyboardInterrupt, EOFError):
        print()
        return False


def prepare(text, destination):
    if text.casefold().split() != ["/review", "falcon"]:
        print("Use /review falcon for the temporary 8-bit adder exercise.")
        return None
    try:
        with TemporaryDirectory(prefix="wayne-review-") as folder:
            root = Path(folder).resolve()
            path = root / _TARGET
            path.parent.mkdir(parents=True)
            path.write_text(_DEMO, encoding="utf-8")
            workspace = Workspace(root)
            preview = workspace.preview(_TARGET)
            print(f"Temporary exercise with a deliberate bug. Local read only.\n"
                  f"Folder: {root}\nFile: {preview.relative} ({preview.size} bytes)")
            if not _confirm("Read this temporary file once?"):
                print("Read cancelled. Nothing sent.")
                return None
            source = workspace.read_local(preview, decision=Decision.APPROVE_ONCE)
            if source != _DEMO:
                print("Unexpected demo contents. Nothing sent.")
                return None
    except (BoundaryError, OSError):
        print("Workspace verification failed. Nothing sent.")
        return None
    prompt = _TASK + "\n\n" + source
    print(f"One-time review by {destination}. Review request and exact source follow.\n{prompt}")
    if not _confirm(f"Send this request and source to {destination} once?"):
        print("Review cancelled. Nothing sent.")
        return None
    return [{"role": "user", "content": prompt}]


def _comparison(expression):
    if type(expression) is not str:
        raise ValueError
    match = re.fullmatch(r"total *(>=|>) *(0|[1-9][0-9]{0,2})", expression)
    if not match:
        raise ValueError
    op = operator.ge if match[1] == ">=" else operator.gt
    threshold = int(match[2])
    return lambda total: op(total, threshold)


def _fields(items):
    if len(items) != 2 or set(dict(items)) != {"first_carry", "fix"}:
        raise ValueError
    return dict(items)


def report(reply):
    try:
        if reply.truncated or type(reply.text) is not str or len(reply.text) > 512:
            raise ValueError
        plan = json.loads(reply.text, object_pairs_hook=_fields)
        if type(plan) is not dict or type(plan["first_carry"]) is not int:
            raise ValueError
        if not 0 <= plan["first_carry"] <= 510:
            raise ValueError
        proposed = _comparison(plan["fix"])
    except (ValueError, RecursionError):
        print("Unverified review. The model returned an unsupported response. No changes made.")
        return

    # Only this exact, previously verified template is supported.
    original = _comparison(_DEMO.removeprefix(_PREFIX).removesuffix(")"))
    first = next(total for total in range(511) if original(total))
    errors = remaining = 0
    for a in range(256):
        for b in range(256):
            total = a + b
            carry, low = divmod(total, 256)
            errors += (original(total), total & 255) != (carry, low)
            remaining += (proposed(total), total & 255) != (carry, low)
    print(f"Local check: carry starts at {first}. The original fails {errors:,} of 65,536 pairs.")
    print("For 254 + 1, the sum fits in one byte. Carry should start at 256.")
    if plan["first_carry"] != first or remaining:
        print("Model review failed verification.")
        if plan["first_carry"] != first:
            print(f"The model reported carry starting at {plan['first_carry']} instead of {first}.")
        print(f"Proposed comparison {plan['fix']} fails {remaining:,} pairs.")
    else:
        print(f"Verified suggestion: {plan['fix']}. All 65,536 pairs pass.")
    print("No changes made.")


def local(text):
    request = prepare(text, "local Ollama")
    if request is None:
        return
    try:
        reply = brain.generate(request, purpose="proposal", structured=True, max_tokens=100)
    except (brain.ModelError, KeyboardInterrupt):
        print("Review unavailable. No changes made.")
        return
    report(reply)
