"""Isolated Wayne conversation experiment. Only sends fixed benchmark inputs."""
import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time_ns

from wayne.providers.codex_adapter import open_server

from benchmarks.benchmark_cases import CASES, grade
from personality import SYSTEM_PROMPT


def instructions(case):
    text = SYSTEM_PROMPT + (
        "\nThis is a text-only simulation. No tools, files, saved memory or actions "
        "are available. Answer directly as Wayne."
    )
    if case.history:
        text += "\nEarlier dialogue in this simulation (role, text): " + json.dumps(case.history)
    return text


async def benchmark(cases, cwd):
    async with open_server(cwd) as server:
        folder = Path(__file__).resolve().parents[1] / "benchmark_results"
        folder.mkdir(exist_ok=True)
        path = folder / f"codex-{time_ns()}.jsonl"
        print(path, flush=True)
        with path.open("x") as out:
            for case in cases:
                async with asyncio.timeout(120):
                    chat = await server.start_thread(cwd, instructions(case))
                    reply = await chat.reply(case.prompt)
                    row = dict(case=case.name, model=chat.model, answer=reply.text,
                               status=grade(reply.text, case.expected), first_text_s=chat.first_text_s,
                               elapsed_s=chat.elapsed_s, rubric=case.rubric)
                print(json.dumps(row), file=out, flush=True)
                print(case.name, row["status"], row["answer"][:100], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true",
                        help="Send synthetic cases to Codex using ChatGPT usage limits")
    parser.add_argument("--case", action="append", choices=[c.name for c in CASES])
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        asyncio.run(benchmark([c for c in CASES if not args.case or c.name in args.case], folder))
