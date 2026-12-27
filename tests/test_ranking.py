from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import config
from wayne.routing.eligibility import Request, Scope
from wayne.routing.ranking import Task, Turn, suggest
from wayne.routing.registry import Status, catalog


class RankingTests(TestCase):
    def setUp(self):
        providers = catalog()
        self.ready = {
            "ollama": replace(providers["ollama"], status=Status.INSTALLED),
            "codex": replace(providers["codex"], model="fixture", status=Status.CONNECTED),
        }
        self.prefs = replace(config.ROUTING, priority="intelligence", fallback="simple_only",
                             casual_chat="local_except_nuanced", cloud_chat="ordinary_only")
        self.chat = Request(scope=Scope.ORDINARY, cloud_chat_enabled=True)
        self.lesson = Turn("codex", Task.TEACHING)

    def route(self, text, previous=None, **changes):
        result = suggest(text, replace(self.chat, **changes), self.ready, self.prefs,
                         previous=previous)
        if result.provider:
            self.assertIn(result.provider, result.eligibility.candidates)
        return result

    def test_casual_opening_does_not_pin_later_work(self):
        first = self.route("Hey!")
        self.assertEqual(first.provider, "ollama")
        for text in ("Build a compiler", "Draft a grant application", "I feel overwhelmed",
                     "Why do transistors switch?", "Why do stars shine?", "Teach me recursion"):
            self.assertEqual(self.route(text, Turn(first.provider, first.task)).provider, "codex")

    def test_context_over_length(self):
        for provider in ("ollama", "codex"):
            previous = Turn(provider, Task.TEACHING)
            for text in ("why?", "And one more?", "What is its width now?", "3 V", "Give me another example",
                         "Wait, I meant 255 + 1", "I don't understand any of that"):
                outcome = self.route(text, previous)
                self.assertEqual(outcome.provider, provider)
                self.assertIs(outcome.task, Task.TEACHING)

    def test_topic_changes(self):
        self.assertEqual(self.route("Thanks!", self.lesson).provider, "ollama")
        previous = Turn("ollama", Task.TECHNICAL)
        self.assertEqual(self.route("New topic: why is the sky blue?", previous).provider, "codex")
        self.assertEqual(self.route("I'm discouraged.", previous).provider, "codex")

    def test_context_is_never_silently_transferred(self):
        for labels in (dict(scope=Scope.PRIVATE), dict(override="ollama"),
                       dict(context=frozenset({"prior_local_turns"}))):
            outcome = self.route("why?", self.lesson, **labels)
            self.assertIsNone(outcome.provider)
            self.assertEqual(outcome.reason, "context handoff required")

    def test_privacy_and_no_eligible_destination(self):
        self.assertEqual(self.route("Explain the circuit", scope=Scope.PRIVATE).provider, "ollama")
        for labels in (dict(local_tool=True), dict(scope=Scope.PRIVATE, override="codex"),
                       dict(context=frozenset({"file_contents"})), dict(capability="shell")):
            self.assertIsNone(self.route("explain", **labels).provider)

    def test_fallback_preferences(self):
        self.ready["codex"] = replace(self.ready["codex"], status=Status.PAUSED)
        outcome = self.route("Debug my script")
        self.assertIsNone(outcome.provider)
        self.assertEqual(outcome.reason, "ask before fallback")
        self.assertEqual(self.route("hi").provider, "ollama")
        self.assertEqual(self.route("Debug my script", override="ollama").provider, "ollama")
        self.prefs = replace(self.prefs, fallback="wait")
        self.assertEqual(self.route("Debug my script").reason, "wait for provider")

    def test_missing_provider_and_manual_preferences(self):
        self.prefs = replace(self.prefs, casual_chat="codex")
        self.assertEqual(self.route("hi").provider, "codex")
        del self.ready["codex"]
        self.assertEqual(self.route("hi").provider, "ollama")
        self.assertIsNone(self.route("Teach me recursion").provider)

    def test_ambiguity_favors_codex_only_when_eligible(self):
        casual = Turn("ollama", Task.SIMPLE)
        text = "Actually, can we do better?"
        self.prefs = replace(self.prefs, ambiguous_provider="codex")
        result = self.route(text, casual)
        self.assertEqual(result.provider, "codex")
        self.assertEqual(result.reason, "quality tie-breaker")
        self.assertEqual(self.route(text, casual, override="ollama").provider, "ollama")
        self.assertEqual(self.route(text, casual, scope=Scope.PRIVATE).provider, "ollama")
        self.assertEqual(self.route(text, casual, scope=Scope.UNKNOWN).provider, "ollama")
        self.assertIsNone(self.route(text, casual, context=frozenset({"file_contents"})).provider)
        self.ready["codex"] = replace(self.ready["codex"], status=Status.PAUSED)
        self.assertEqual(self.route(text, casual).reason, "ask before fallback")
        self.prefs = replace(self.prefs, ambiguous_provider="ollama")
        self.assertEqual(self.route(text, casual).provider, "ollama")

    def test_ranking_does_not_call_models_or_retain_text(self):
        with patch("wayne.brain.generate") as model, patch("httpx.get") as probe:
            result = self.route("Explain my private-example-42", scope=Scope.PRIVATE)
            self.assertNotIn("private-example-42", repr(result))
            model.assert_not_called()
            probe.assert_not_called()
