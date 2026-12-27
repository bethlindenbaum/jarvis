"""Declarative preferences only. A preference is never a transfer authorization."""
from dataclasses import dataclass, fields
from typing import Literal, get_args


@dataclass(frozen=True, slots=True)
class RoutingPreferences:
    ambiguous_provider: Literal["codex", "ollama"]
    priority: Literal["intelligence", "balanced", "efficiency", "privacy"]
    casual_chat: Literal["local", "codex", "local_except_nuanced"]
    cloud_chat: Literal["ask_each", "ask_session", "ordinary_only", "never"]
    saved_preferences: Literal["ask", "local_only", "authorized"]
    project_descriptions: Literal["ask", "local_only", "authorized"]
    summaries: Literal["ask", "local_only", "authorized"]
    visibility: Literal["verbose", "switches", "hidden"]
    fallback: Literal["ask", "simple_only", "wait"]
    escalation: Literal["never", "ask", "when_permitted"]
    usage: Literal["adaptive", "moderate", "economy", "performance"]

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not str or value not in get_args(field.type):
                raise ValueError(f"Invalid routing preference: {field.name}")

    def usage_policy(self, *, reliable_allowance: bool = False) -> str:
        if self.usage == "adaptive" and reliable_allowance is not True:
            return "moderate"
        return self.usage

    def sharing_rule(self, category: str) -> str:
        """Baseline for eligible cloud conversations. Unknown data stays local."""
        if self.cloud_chat == "never":
            return "local_only"
        return {
            "persona": "authorized",
            "names": "authorized",
            "relevant_authorized_turns": "authorized",
            "saved_preferences": self.saved_preferences,
            "project_descriptions": self.project_descriptions,
            "summaries": self.summaries,
            "private_data": "ask",
            "file_contents": "ask",
            "screen_contents": "ask",
            "camera": "separate_permission",
            "microphone": "separate_permission",
            "credentials": "local_only",
        }.get(category, "local_only")
