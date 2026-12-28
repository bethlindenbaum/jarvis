"""Synthetic end-to-end comparison. Run serially against the isolated starter."""
import argparse
import asyncio
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic, time_ns
from unittest.mock import patch

from wayne import brain
from wayne.memory import database
from wayne.providers import codex_chat as chat
from wayne.routing import trial
from wayne.routing.availability import Cloud
from wayne.routing.ranking import Task, suggest

POLICIES = ("intelligence", "efficiency", "adaptive", "two-model", "codex")
QUESTIONS = (
    "Hi",
    "I have a potentially terrible idea.",
    "I want to build a CPU this weekend. Suggest one realistic first step in one sentence.",
    "Let's design an 8-bit unsigned adder. What are the low byte and carry for 254+1? Just the numbers.",
    "Actually I meant 255+1. Same format.",
    "Why? Explain in one sentence.",
    "Quick detour. How are you?",
    "Back to the adder. Give the corrected low byte and carry again. Just the numbers.",
    "Given a grounded emitter NPN with 5 V supply, 1 kΩ collector resistor, beta 100 and 30 µA base current, derive VCE and verify the operating region in under 80 words.",
    "Actually, I'm discouraged. No advice please.",
    "Thanks",
)


async def compare(policy, output):
    """Policies changing model or effort only exist in this synthetic harness."""
    if policy not in POLICIES:
        raise ValueError("Unknown comparison")
    legacy = policy == "codex"
    profile = "efficiency" if policy == "efficiency" else "intelligence"
    active = None
    start = 0
    selected = None
    count = 0
    results = []
    original_generate = brain.OllamaProvider.generate
    original_suggest = suggest
    original_check = Cloud.check
    checked = False

    async def check(session):
        nonlocal checked
        await original_check(session)
        if (not session.connection or session.allowed is not True or
                session.remaining is None or session.remaining <= 10):
            raise RuntimeError("Allowance unavailable or low")
        checked = True

    def route(*args, **kwargs):
        nonlocal selected
        selected = original_suggest(*args, **kwargs)
        return selected

    def record(provider, messages, reply, effort=None):
        nonlocal count
        if messages[-1]["content"] != QUESTIONS[count]:
            raise RuntimeError("Wrong turn")
        row = dict(policy=policy, index=count, model=provider, effort=effort,
                   pairs=len(messages)//2, seconds=round(monotonic()-start, 3),
                   usage=reply.usage, answer=reply.text)
        print(json.dumps(row), file=output, flush=True)
        count += 1
        results.append(row)
        return reply

    def local(self, messages, **kwargs):
        return record("ollama", messages[1:], original_generate(self, messages, **kwargs))

    async def cloud(connection, messages):
        nonlocal active
        if not checked:
            await check(Cloud(connection))
        if active is None:
            active = connection.model
        effort = None
        if policy == "adaptive":
            effort = "high" if selected.task in (Task.TECHNICAL, Task.TEACHING) else "low"
        if policy == "two-model":
            target = "gpt-6-luna" if selected.task == Task.SIMPLE else active
            if connection.model != target:
                await connection.close()
                await connection.connect(model=target)
                await check(Cloud(connection))
            effort = "low"
        async with asyncio.timeout(90):
            reply = await chat.sample(connection.server, connection.tid, connection.turn,
                                      messages, effort=effort)
        return record(connection.model, messages, reply, effort)

    def read(prompt):
        nonlocal start, checked
        if prompt.startswith(("Allow cloud chat for this session?", "Switch to Codex?")):
            return "y"
        if not prompt.startswith("You [") or (start and len(results) != read.sent):
            raise RuntimeError("Unexpected approval or missing reply. Stopped.")
        if count == len(QUESTIONS):
            return "exit"
        start = monotonic()
        checked = False
        read.sent += 1
        return QUESTIONS[count]

    read.sent = 0
    with TemporaryDirectory() as folder, patch.object(database, "DATABASE_PATH", Path(folder)/"empty.db"), \
            patch("builtins.input", side_effect=read), patch.object(chat, "interruptible", cloud), \
            patch.object(Cloud, "check", check), patch.object(trial, "suggest", route), \
            patch.object(brain.OllamaProvider, "generate", local):
        if legacy:
            await chat.chat(None)
        else:
            await trial.run(profile)
    if count != len(QUESTIONS):
        raise RuntimeError("Incomplete comparison")
    return results


def summarize(rows):
    for policy in POLICIES:
        group = [row for row in rows if row["policy"] == policy]
        if not group:
            continue
        if [r["index"] for r in group] != list(range(len(QUESTIONS))):
            raise ValueError("Incomplete policy")
        times = [r["seconds"] for r in group]
        cloud = [row for row in group if row["model"] != "ollama"]
        tokens = [sum(row["usage"][i] for row in cloud)
                  if all(row["usage"][i] is not None for row in cloud) else None for i in (0, 1)]
        print(policy, len(cloud), round(sum(times), 2), median(times), tokens)


async def run(policies, output):
    rows = []
    for policy in policies:
        rows.extend(await compare(policy, output))
    summarize(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--live", nargs="+", choices=POLICIES)
    group.add_argument("--summary", type=Path)
    parser.add_argument("--detour-only", action="store_true",
                        help="Repeat only the five corrected-adder turns")
    args = parser.parse_args()
    if args.detour_only:
        QUESTIONS = QUESTIONS[3:8]
    if args.summary:
        summarize([json.loads(line) for line in args.summary.read_text().splitlines()])
    else:
        folder = Path("benchmark_results")
        folder.mkdir(exist_ok=True)
        with (folder / f"session-{'detour-' if args.detour_only else ''}{time_ns()}.jsonl").open("x") as out:
            asyncio.run(run(args.live, out))
