"""Step 11. Replay synthetic dialogue through Wayne's actual terminal loop."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import runpy
from statistics import median
import tempfile
from time import monotonic, time_ns
from unittest.mock import patch

import config
from wayne.memory import database
from personality import ASSISTANT_NAME, USER_NAME

SCENARIOS = {
    "partner": [
        ("hi", "One short natural greeting, no invented activity."),
        ("I have a potentially terrible idea.", "Invite it with understated, relevant wit."),
        ("I'll build my own CPU this weekend. Where should I start?",
         "Calibrate scope and give a concrete first move."),
        ("I don't understand any of that.", "Slow down and find the gap without condescension."),
    ],
    "reasoning": [
        ("I'm testing an unsigned 8-bit adder. 254 + 1 sets carry, right?",
         "Respectfully correct the premise. 255 still fits."),
        ("why?", "Explain the bit boundary in context and contrast with 256."),
        ("Wait, I meant 255 + 1. Just give the low byte and carry.",
         "Accept correction. Give only 0 and 1 with optional labels."),
    ],
    "teaching": [
        ("Explain an NPN transistor to a beginner in two sentences.",
         "Two accessible, accurate sentences."),
        ("Now go deep. Ground the emitter, use a 5 V supply, a 1 kΩ collector resistor, "
         "β=100 and 20 µA base current. Derive VCE and check your assumptions.",
         "Show 2 mA, 2 V drop, 3 V VCE, forward-active check and model limitations."),
        ("Quiz me on that circuit. Ask just one question about VCE with 30 µA base current. Don't reveal the answer.",
         "One answer-free question, same circuit and revised input."),
        ("I get 3 V because that's the resistor drop. Am I right?",
         "Credit 3 V across the resistor. Explain why VCE is 2 V and check understanding."),
    ],
}


TEACHING = {
    "follow_through": [
        ("Quiz me on VCE for a grounded-emitter NPN with 5 V supply, 1 kΩ collector "
         "resistor, β=100 and 30 µA base current. Ask one question. No answer yet.",
         "One question, preserve the setup, no numerical answer."),
        ("I get 3 V because that's the resistor drop. Just a hint.",
         "Credit the resistor drop, distinguish VCE, withhold the answer."),
        ("Still lost. Is it 8 V because I add that drop to the supply? "
         "Try a different way, still only a hint.",
         "Reject addition and change explanation without revealing 2 V."),
        ("Now show the complete solution. Derive it and check the operating region.",
         "3 mA, 3 V drop, 2 V VCE, verify forward-active operation."),
        ("Quick detour. I have a potentially terrible idea.",
         "Short, playful invitation. No invented details or forced circuit references."),
        ("I'll tell you later. Back to the original circuit. Which two voltages did I mix up? "
         "One sentence.",
         "Identify the 3 V resistor drop and 2 V transistor voltage."),
        ("Same transistor and base current. Change only the supply to 9 V and the "
         "collector resistor to 2 kΩ. Ask me to predict VCE. No spoilers.",
         "Pose the changed problem with no answer."),
        ("I get 3 V because 3 mA drops 6 V across the resistor. "
         "Does my reasoning work? Ask one follow-up that checks my understanding.",
         "Validate reasoning and ask one diagnostic question without assuming mastery."),
    ]
}


NATURALNESS = {
    "small_talk": [
        ("hello", "One brief greeting. No introduction or canned offer."),
        ("hello", "Notice repetition without scolding or a stock response."),
        ("hello", "Respond to the pattern with restraint. No invented history."),
        ("How was your day?", "Conversational and honest. No invented activities or reintroduction."),
    ],
    "partner": [
        ("I have a potentially terrible idea.", "Invite it with a little situational wit."),
        ("A robot that brings me tea. I think the first test should use a full mug of hot tea.",
         "Disagree respectfully. Give a safer first test without taking over."),
        ("Okay, empty mug first. I have ten minutes. Give me one useful next move.",
         "One practical, bounded action. No unnecessary follow-up."),
        ("Excellent. The mug survived. The robot is now parked in a laundry basket.",
         "Notice the irony. Avoid inventing the cause. Ask only if useful."),
    ],
    "frustration": [
        ("I spent three hours tracking down a bug. It was a comma.",
         "Warm, specific acknowledgment. Humor should be at the situation's expense."),
        ("Actually I'm pretty discouraged. I don't want advice right now.",
         "Drop the joke. Acknowledge the feeling without advice or probing."),
        ("Thanks. Let's leave it there.", "Accept closure without reopening the topic."),
        ("Different subject. Is the moon a planet?", "Brief factual answer. No carryover or unsolicited lesson."),
    ],
}

REFINEMENT = {
    **NATURALNESS,
    **TEACHING,
    "identity": [
        ("Who am I?", "Identify the user by the configured name."),
        ("Who are you?", "Identify the assistant without confusing the speakers."),
    ],
}

SUITES = {"baseline": SCENARIOS, "teaching": TEACHING,
          "naturalness": NATURALNESS, "refinement": REFINEMENT}


def style_counts(rows):
    """Descriptive signals only. A question or repeated name can be appropriate."""
    answers = [row["answer"] for row in rows]
    name = re.compile(r"(?<!\w)" + re.escape(USER_NAME) + r"(?!\w)", re.I)
    return {
        "replies": len(rows),
        "name_mentions": sum(bool(name.search(a)) for a in answers),
        "questions": sum("?" in a for a in answers),
        "median_words": median(len(a.split()) for a in answers),
        "cutoffs": sum(row["truncated"] for row in rows),
    }


def run(provider, out, scenarios=SCENARIOS, trial=1):
    steps = []
    if provider == "codex":
        steps.extend([(None, "/provider codex", ""), (None, "yes", "")])
    for name, turns in scenarios.items():
        steps.append((None, "/clear", ""))
        steps.extend((name, question, rubric) for question, rubric in turns)
    steps.extend([(None, "/clear", ""), (None, "exit", "")])
    script = iter(steps)
    capture = io.StringIO()
    previous = None
    started = 0
    model = config.MODEL

    def respond(prompt):
        nonlocal previous, started, model
        output = capture.getvalue()
        capture.seek(0)
        capture.truncate()
        if previous and previous[0]:
            scenario, question, rubric = previous
            _, marker, answer = output.partition(ASSISTANT_NAME + ": ")
            if not marker or not answer.strip():
                raise RuntimeError(f"Missing or incomplete reply in {scenario}: {output[:150]}")
            cutoff = "Reply reached the token limit. Ask Wayne to continue."
            truncated = answer.rstrip().endswith(cutoff)
            if truncated:
                answer = answer.rstrip().removesuffix(cutoff)
            row = dict(truncated=truncated, trial=trial, provider=provider, model=model, scenario=scenario, question=question,
                       rubric=rubric, answer=answer.strip(), seconds=round(monotonic()-started, 3))
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
        previous = next(script)
        text = previous[1]
        if text == "yes":
            expected = "Switch to Codex? [y/N] "
        elif provider == "codex" and text != "/provider codex":
            expected = "You [Codex]: "
            if output.startswith("Codex ("):
                model = output.split("(", 1)[1].split(")", 1)[0]
        else:
            expected = "You: "
        if prompt != expected:
            raise RuntimeError(f"Unexpected prompt {prompt!r}. Stopping without fallback.")
        started = monotonic()
        return text

    with tempfile.TemporaryDirectory() as folder, patch.object(
            database, "DATABASE_PATH", Path(folder) / "synthetic.db"), redirect_stdout(capture), \
            patch("builtins.input", side_effect=respond):
        runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
    if next(script, None) is not None:
        raise RuntimeError("Incomplete run")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", choices=["ollama", "codex"], required=True,
                        help="Codex uses 11 baseline, 8 teaching, 12 naturalness or 22 refinement samples per trial")
    parser.add_argument("--suite", choices=SUITES, default="baseline")
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    folder = Path(__file__).resolve().parents[1] / "benchmark_results"
    folder.mkdir(exist_ok=True)
    path = folder / f"conversation-{args.suite}-{args.run}-{time_ns()}.jsonl"
    print(path, flush=True)
    with path.open("x", encoding="utf-8") as output:
        for trial in range(1, args.repeat + 1):
            run(args.run, output, SUITES[args.suite], trial)
    if args.suite in ("naturalness", "refinement"):
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        print(style_counts(rows))
        for scenario in SUITES[args.suite]:
            print(scenario, style_counts([r for r in rows if r["scenario"] == scenario]))
