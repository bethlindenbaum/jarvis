"""Small, paired live probes. No account data or real dialogue stored."""
import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, time_ns

from benchmarks.discover_models import catalog
from wayne.providers import codex_chat as chat
from wayne.routing.availability import Cloud

QUESTIONS = (
    "Hey Wayne.",
    "I spent three hours debugging. It was a comma. No advice please.",
    "In one sentence, explain why a transistor can act as a switch.",
    "An 8-bit ALU adds 127 and 1. Give unsigned low byte, carry and signed overflow, in that order. Just numbers.",
    "Actually make that 255 plus 1. Same format.",
    "Find the smallest nonnegative integer with remainders 2, 3 and 4 when divided by 5, 7 and 9 respectively. Give the number and a one-line check.",
)


async def compare(out, model, effort):
    with TemporaryDirectory() as cwd, open(chat.STARTER) as f:
        tid = f.read().strip()
        async with chat.open_server(cwd, experimental=True) as server:
            models = await catalog(server)
            if model and model not in models:
                raise ValueError("Not listed")
            turn, active = await chat.prepare(server, tid, cwd, model=model)
            if effort and effort not in models[active][1]:
                raise ValueError("Unsupported effort")
            connection = chat.Connection(tid)
            connection.server = server
            health = Cloud(connection)
            history = []
            for i, text in enumerate(QUESTIONS):
                if i not in (1, 4):
                    history.clear()
                await health.check()
                if (not health.connection or health.allowed is not True or
                        health.remaining is None or health.remaining <= 10):
                    raise RuntimeError("Allowance unavailable or low")
                history.append(dict(role="user", content=text))
                start = monotonic()
                async with asyncio.timeout(90):
                    reply = await chat.sample(server, tid, turn, history, effort=effort)
                row = dict(model=active, effort=effort, case=i, seconds=round(monotonic()-start, 3),
                           tokens=reply.usage, answer=reply.text)
                print(json.dumps(row), file=out, flush=True)
                print(active, effort, i, row["seconds"], flush=True)
                history.append(dict(role="assistant", content=reply.text))


async def run(out):
    for model, effort in [(None, None), ("gpt-6-luna", "low"), (None, "high"), (None, "low")]:
        try:
            await compare(out, model, effort)
        except chat.FAILURES as error:
            print(model, effort, type(error).__name__, "probe stopped", flush=True)
            if not model and not effort:
                raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    dest = Path("benchmark_results")
    dest.mkdir(exist_ok=True)
    with (dest / f"intelligence-{time_ns()}.jsonl").open("x") as out:
        asyncio.run(run(out))
