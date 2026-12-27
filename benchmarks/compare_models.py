"""Step 10.6. Compare installed local models using a fixed, isolated workload."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from time import monotonic

from benchmarks.benchmark_cases import CASES, grade
from config import COMPARISON_MODELS, CONTEXT_SIZE, REPLY_RESERVE
from personality import SYSTEM_PROMPT

OPTIONS = dict(num_ctx=CONTEXT_SIZE, num_predict=REPLY_RESERVE, temperature=0, seed=42)


def measure(client, model, case):
    messages = case.messages(SYSTEM_PROMPT)
    start = monotonic()
    first = None
    parts = []
    last = None
    for chunk in client.chat(model=model, messages=messages, stream=True, think=False, options=OPTIONS):
        content = chunk.message.content
        if content:
            if first is None:
                first = monotonic() - start
            parts.append(content)
        last = chunk
    elapsed = monotonic() - start
    answer = "".join(parts).strip()
    if not answer or not last.done:
        raise ValueError("Empty or interrupted response")
    rate = last.eval_count * 1e9 / last.eval_duration if last.eval_count and last.eval_duration else None
    return dict(answer=answer, status="truncated" if last.done_reason == "length"
                else grade(answer, case.expected), first_text_s=first, elapsed_s=elapsed,
                input_tokens=last.prompt_eval_count, output_tokens=last.eval_count,
                tokens_per_second=rate, load_ns=last.load_duration)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="Preview cases without inference")
    parser.add_argument("--model", action="append", help="Installed local model. Repeat to compare.")
    parser.add_argument("--case", action="append", choices=[c.name for c in CASES])
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    cases = [c for c in CASES if not args.case or c.name in args.case]
    if args.list:
        for case in cases:
            print(case.name, "auto" if case.expected else "review", case.rubric)
        return
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    import ollama
    from httpx import HTTPError, get
    client = ollama.Client(host="http://127.0.0.1:11434", timeout=180, trust_env=False)
    models = args.model or COMPARISON_MODELS
    try:
        # This Ollama SDK version drops remote_host from list responses.
        tags = get("http://127.0.0.1:11434/api/tags", trust_env=False)
        tags.raise_for_status()
        installed = {item["model"]: item for item in tags.json()["models"]}
    except (ConnectionError, HTTPError, ollama.ResponseError) as exc:
        parser.error(f"Local Ollama unavailable: {exc}")
    for model in models:
        entry = installed.get(model)
        if (not entry or "cloud" in model.lower() or entry.get("remote_host")
                or entry.get("remote_model")):
            parser.error(f"Expected an installed local model: {model}")
    folder = Path(__file__).resolve().parents[1] / "benchmark_results"
    folder.mkdir(exist_ok=True)
    path = folder / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".jsonl")
    print("Results:", path, flush=True)
    errors = 0
    with path.open("x", encoding="utf-8") as out:
        for model in models:
            counts = Counter()
            for trial in range(1, args.repeat + 1):
                for case in cases:
                    row = dict(version=1, model=model, digest=installed[model]["digest"],
                               trial=trial, case=case.name, options=OPTIONS, think=False,
                               messages=case.messages(SYSTEM_PROMPT), expected=case.expected,
                               rubric=case.rubric)
                    try:
                        row.update(measure(client, model, case))
                    except (ConnectionError, HTTPError, ollama.ResponseError, ValueError) as exc:
                        row.update(status="error", error=str(exc))
                        errors += 1
                    counts[row["status"]] += 1
                    print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                    print(model, trial, case.name, row["status"], row.get("answer", row.get("error")), flush=True)
            print(model, dict(counts))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
