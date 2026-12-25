"""Run explicitly to compare two locally installed models on identical messages."""
from time import monotonic
import brain
from config import COMPARISON_MODELS
from personality import SYSTEM_PROMPT

CASES = {
    "Unsupported claim": [
        ("user", "Do you know my favorite color?"),
        ("assistant", "Yes, deep blue."),
        ("user", "Did I actually tell you my favorite color?"),
    ],
    "Brief greeting": [("user", "hello")],
    "Multiple ideas": [("user", "Suggest three different software engineering projects in a numbered list. One sentence each.")],
    "Technical depth": [
        ("user", "Explain transistors."),
        ("assistant", "Transistors can act as switches or amplifiers."),
        ("user", "Teach me for an exam in three paragraphs. Compare BJTs and MOSFETs, include the terminals and controlling quantities, and work through a numerical circuit example."),
    ],
}

if __name__ == "__main__":
    for model in COMPARISON_MODELS:
        for label, turns in CASES.items():
            messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            messages.extend({"role": r, "content": c} for r, c in turns)
            start = monotonic()
            result = brain.generate(messages, model=model, benchmark=True)
            print(model, label, round(monotonic() - start, 1), "seconds")
            print(result.text, flush=True)
