"""Replay Step 11.5 synthetic conversations through the actual automatic trial."""
import argparse
import asyncio
from pathlib import Path
import json
from statistics import median
from time import monotonic, time_ns
from unittest.mock import patch

from benchmarks.evaluate_conversation import SUITES
from wayne.routing import trial
from wayne import brain

REPEATS = {"baseline": 1, "teaching": 2, "naturalness": 2}


def cases():
    for suite, count in REPEATS.items():
        for repeat in range(1, count + 1):
            for scenario, turns in SUITES[suite].items():
                for index, (question, _) in enumerate(turns, 1):
                    yield dict(suite=suite, trial=repeat, scenario=scenario, index=index,
                               question=question)


def returns_to_lesson(case):
    return case["suite"] == "teaching" and case["index"] == 6


def summarize(rows):
    """Fail on missing or reordered turns. Never print raw dialogue."""
    switches = 0
    previous = None
    for case, row in zip(cases(), rows, strict=True):
        if any(row[key] != value for key, value in case.items()):
            raise ValueError("Unexpected scenario or prompt order")
        if row["provider"] not in ("ollama", "codex"):
            raise ValueError("Unknown provider")
        if case["index"] == 1:
            previous = None
        if row["provider"] != previous:
            if row["pairs"] and not (returns_to_lesson(case) and row["pairs"] == 4):
                raise ValueError("Unexpected history after reset or switch")
            switches += int(previous is not None)
        previous = row["provider"]
    print("Provider switches within conversations:", switches)
    for name in ("ollama", "codex", "all"):
        times = [r["seconds"] for r in rows if name == "all" or r["provider"] == name]
        if times:
            print(f"{name}: {len(times)} replies, {sum(times):.1f}s total, {median(times):.2f}s median")


async def run(output):
    pending = iter(item for case in cases() for item in ([None, case] if case["index"] == 1 else [case]))
    rows = []
    expected = []
    current = None
    started = None
    previous = None
    generate = brain.OllamaProvider.generate
    sample = trial.codex_chat.interruptible

    def check(provider, messages):
        nonlocal previous
        if returns_to_lesson(current):
            lesson = rows[-5:-1]
            if len(messages) != 9 or any(row["provider"] != provider for row in lesson):
                raise RuntimeError("Missing original lesson or wrong provider")
            expected[:] = [dict(role=role, content=row[key]) for row in lesson
                           for role, key in (("user", "question"), ("assistant", "answer"))]
        elif previous != provider:
            expected.clear()
        latest = dict(role="user", content=current["question"])
        if len(messages) % 2 != 1 or messages != (expected + [latest])[-len(messages):]:
            raise RuntimeError("Unexpected context in synthetic trial")

    def record(provider, messages, reply):
        nonlocal previous
        expected[:] = messages + [dict(role="assistant", content=reply.text)]
        previous = provider
        row = dict(**current, provider=provider, seconds=round(monotonic()-started, 3),
                   pairs=len(messages)//2, usage=reply.usage, answer=reply.text)
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), file=output, flush=True)
        return reply

    def local(self, messages, **kwargs):
        check("ollama", messages[1:])
        return record("ollama", messages[1:], generate(self, messages, **kwargs))

    async def cloud(connection, messages):
        check("codex", messages)
        return record("codex", messages, await sample(connection, messages))

    def read(prompt):
        nonlocal current, started, previous, sent
        if prompt.startswith("Authorize automatic cloud chat"):
            return "y"
        if not prompt.startswith("You [Auto trial]"):
            raise RuntimeError("Stopped at additional confirmation: " + prompt)
        if len(rows) != sent:
            raise RuntimeError("Missing reply. No retry.")
        current = next(pending, False)
        if current is False:
            return "/routing off"
        if current is None:
            previous = None
            expected.clear()
            return "/clear"
        started = monotonic()
        sent += 1
        return current["question"]

    sent = 0
    with patch("builtins.input", side_effect=read), patch.object(brain.OllamaProvider, "generate", local), \
            patch.object(trial.codex_chat, "interruptible", cloud):
        await trial.run()
    if len(rows) != len(list(cases())):
        raise RuntimeError("Incomplete trial")
    summarize(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--summary", type=Path, help="Inspect a saved trial offline")
    mode.add_argument("--live", action="store_true",
                        help="Send synthetic examples to Ollama and Codex using allowance")
    parser.add_argument("--teaching-only", action="store_true",
                        help="Use only the two interrupted-lesson scenarios")
    args = parser.parse_args()
    if args.teaching_only:
        REPEATS = {"teaching": 2}
    if args.summary:
        summarize([json.loads(line) for line in args.summary.read_text().splitlines()])
        raise SystemExit
    folder = Path("benchmark_results")
    folder.mkdir(exist_ok=True)
    with (folder / f"routing-trial-{time_ns()}.jsonl").open("x") as output:
        asyncio.run(run(output))
