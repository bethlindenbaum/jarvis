"""Explicit local previews. Never infer actual consent or read a live transcript."""
from dataclasses import replace

import config
from .eligibility import Request, Scope
from .ranking import Suggestion, Task, Turn, suggest
from .registry import Status, catalog

_NAMES = {"codex": "Codex", "ollama": "Ollama"}
_TASKS = {
    Task.SIMPLE: "simple conversation",
    Task.NUANCED: "nuanced conversation",
    Task.TECHNICAL: "technical reasoning",
    Task.TEACHING: "teaching",
    Task.GENERAL: "general or uncertain",
}
_REASONS = {
    "no eligible provider": "No model qualifies for this request.",
    "context handoff required": "The previous provider is ineligible. Pause for a context handoff.",
    "continue current topic": "Keep this follow-up with the provider that has the context.",
    "manual selection": "The requested provider is eligible.",
    "quality tie-breaker": "The task is uncertain, so your preferred provider breaks the tie.",
    "task preference": "This provider matches your preference for this task.",
    "wait for provider": "Wait for the preferred provider to become available.",
    "ask before fallback": "The preferred provider is unavailable. Ask before using a fallback.",
    "only eligible provider": "Only one provider meets the current constraints.",
}


def explain(result: Suggestion) -> str:
    """Render only known labels. Never include input, custom keys or raw errors."""
    lines = [
        "Recommendation: " + _NAMES.get(result.provider, "None"),
        "Task: " + _TASKS.get(result.task, "not classified"),
        "Reason: " + _REASONS.get(result.reason, "Unknown decision."),
    ]
    excluded = dict(result.eligibility.excluded)
    for key, name in _NAMES.items():
        if key in result.eligibility.candidates:
            status = "eligible"
        elif key in excluded:
            status = excluded[key].value
        else:
            status = "not in inventory"
        lines.append(f"{name}: {status}")
    return "\n".join(lines)


def handle_routing(text: str) -> bool:
    parts = text.split(maxsplit=2)
    if not parts or parts[0].casefold() != "/routing":
        return False
    mode = parts[1].casefold() if len(parts) > 1 else ""
    ordinary = Request(scope=Scope.ORDINARY, cloud_chat_enabled=True)
    private = Request(scope=Scope.PRIVATE)
    if mode == "demo" and len(parts) == 2:
        lesson = Turn("codex", Task.TEACHING)
        cases = [
            ("Greeting", "Hello", ordinary, None),
            ("Uncertain task", "Any thoughts?", ordinary, None),
            ("Follow-up after a Codex lesson", "Why?", ordinary, lesson),
            ("Private follow-up after a Codex lesson", "Why?", private, lesson),
            ("File contents", "Review this", replace(ordinary, context=frozenset({"file_contents"})), None),
        ]
    elif mode in ("test", "private") and len(parts) == 3:
        cases = [("Standalone request", parts[2], private if mode == "private" else ordinary, None)]
    else:
        print("Use /routing demo, /routing test <message> or /routing private <message>.")
        return True

    providers = catalog()
    ready = {
        "ollama": replace(providers["ollama"], status=Status.INSTALLED),
        "codex": replace(providers["codex"], status=Status.CONNECTED, model="demo"),
    }
    print("Offline simulation. Both providers assumed ready. Nothing sent or switched.")
    for title, message, request, previous in cases:
        scope = "private" if request.scope is Scope.PRIVATE else "ordinary with cloud chat enabled"
        print(f"\n{title} ({scope})")
        print(explain(suggest(message, request, ready, config.ROUTING, previous=previous)))
    return True
