"""Offline comparison only. No model calls, switching, or permissions granted."""
import argparse
import json
from pathlib import Path
import re

from benchmarks.evaluate_conversation import SUITES

# Simulated manual choices made with knowledge of each scenario's goal.
MANUAL = {
    "baseline": {"partner": "codex", "reasoning": "codex", "teaching": "codex"},
    "teaching": {"follow_through": "codex"},
    "naturalness": {"small_talk": "ollama", "partner": "codex", "frustration": "codex"},
}


def suggest(text, *, active=None, allowed=(), available=(), local_only=False,
            kind="chat"):
    """Inputs are fixture labels. Never infer authorization from prompt text."""
    if kind in ("memory", "command"):
        return "local"
    if kind != "chat":
        return "review"
    eligible = set(allowed).intersection(available, ("ollama", "codex"))
    if local_only:
        eligible.discard("codex")
    if active is not None:
        return active if active in eligible else "pause"
    if not eligible:
        return "pause"
    technical = re.search(r"\b(adder|transistor|circuit|vce|python|cpu|mosfets?|bit|debug)\b",
                          text, re.I)
    if technical and "codex" in eligible:
        return "codex"
    return "ollama" if "ollama" in eligible else "codex"


def load_trace(path, suite, provider):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    size = sum(map(len, SUITES[suite].values()))
    if not rows or len(rows) % size:
        raise ValueError("Incomplete trace")
    groups = {}
    stream = iter(rows)
    for trial in range(1, len(rows) // size + 1):
        for name, turns in SUITES[suite].items():
            group = groups[trial, name] = []
            for question, _ in turns:
                row = next(stream)
                if (row["provider"], row.get("trial", 1), row["scenario"], row["question"]) != (
                        provider, trial, name, question):
                    raise ValueError("Unexpected provider, order or prompt")
                group.append(row)
    return groups


def compare(suite, ollama, codex):
    traces = {p: load_trace(path, suite, p) for p, path in
              (("ollama", ollama), ("codex", codex))}
    if traces["ollama"].keys() != traces["codex"].keys():
        raise ValueError("Unpaired trials")
    for key, rows in traces["ollama"].items():
        active = None
        for row in rows:
            destination = suggest(row["question"], active=active, allowed=traces, available=traces)
            if active and active != destination:
                raise ValueError("Cannot splice different conversation histories")
            active = destination
        for policy, provider in (("manual", MANUAL[suite][key[1]]), ("consistent", "codex"),
                                 ("predicted", active)):
            replies = traces[provider][key]
            yield dict(policy=policy, trial=key[0], scenario=key[1], provider=provider,
                       samples=len(replies), seconds=sum(r["seconds"] for r in replies))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=MANUAL)
    parser.add_argument("ollama")
    parser.add_argument("codex")
    for result in compare(**vars(parser.parse_args())):
        print(json.dumps(result))
