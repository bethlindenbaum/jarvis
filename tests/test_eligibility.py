from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import config
from wayne.routing.eligibility import Request, Scope, Reason, evaluate
from wayne.routing.registry import Status, catalog


class EligibilityTests(TestCase):
    def setUp(self):
        providers = catalog()
        self.ready = {
            "ollama": replace(providers["ollama"], status=Status.INSTALLED),
            "codex": replace(providers["codex"], model="test", status=Status.CONNECTED),
        }
        self.prefs = replace(config.ROUTING, cloud_chat="ordinary_only",
                             saved_preferences="ask", project_descriptions="ask", summaries="ask")
        self.chat = Request(scope=Scope.ORDINARY, cloud_chat_enabled=True)

    def check(self, request, expected, **kwargs):
        result = evaluate(request, self.ready, self.prefs, **kwargs)
        self.assertEqual(result.candidates, set(expected))
        self.assertEqual(set(dict(result.excluded)), set(self.ready) - set(expected))
        return dict(result.excluded)

    def test_ordinary_and_authorized_turns(self):
        self.check(Request(scope=Scope.ORDINARY), ["ollama"])
        context = frozenset({"names", "persona", "relevant_authorized_turns"})
        self.check(replace(self.chat, context=context), self.ready)
        self.check(replace(self.chat, override="codex"), ["codex"])
        self.check(replace(self.chat, override="ollama"), ["ollama"])

    def test_unknown_private_and_overrides(self):
        for request in (Request(), Request(cloud_chat_enabled=True),
                        Request(scope=Scope.PRIVATE, cloud_chat_enabled=True)):
            self.check(request, ["ollama"])
            reasons = self.check(replace(request, override="codex"), [], session_approved=True)
            self.assertIs(reasons["codex"], Reason.LOCAL_ONLY)
        self.check(replace(self.chat, override="missing"), [])

    def test_required_context_cannot_be_dropped_or_auto_shared(self):
        for category in ("private_data", "saved_preferences", "project_descriptions",
                         "summaries", "prior_local_turns", "other"):
            with self.subTest(category=category):
                request = replace(self.chat, context=frozenset({"persona", category}))
                self.check(request, ["ollama"], session_approved=True)
                self.check(replace(request, override="codex"), [])
        self.prefs = replace(self.prefs, summaries="authorized")
        self.check(replace(self.chat, context=frozenset({"summaries"})), self.ready)

    def test_separate_permission_flows_never_auto_route(self):
        for category in ("camera", "microphone", "file_contents", "screen_contents", "credentials"):
            self.check(replace(self.chat, context=frozenset({category})), [])
        for capability in ("falcon_review", "falcon_proposal"):
            self.check(replace(self.chat, capability=capability), [])

    def test_session_consent_has_limited_scope(self):
        self.prefs = replace(self.prefs, cloud_chat="ask_session")
        self.check(self.chat, ["ollama"], session_approved="yes")
        self.check(self.chat, self.ready, session_approved=True)
        for policy in ("never", "ask_each"):
            self.prefs = replace(self.prefs, cloud_chat=policy)
            self.check(self.chat, ["ollama"], session_approved=True)

    def test_offline_private_work_never_falls_back(self):
        self.ready["ollama"] = replace(self.ready["ollama"], status=Status.UNAVAILABLE)
        self.check(Request(scope=Scope.PRIVATE), [])
        self.check(replace(self.chat, override="ollama"), [])
        for state in (Status.CONFIGURED, Status.PAUSED, Status.UNKNOWN, Status.UNAVAILABLE):
            self.ready["codex"] = replace(self.ready["codex"], status=state)
            self.check(self.chat, [])

    def test_untrusted_registry_entries_and_local_commands(self):
        self.ready["third"] = self.ready["ollama"]
        self.ready["codex"] = replace(self.ready["codex"], cloud=False)
        self.check(self.chat, ["ollama"])
        self.check(replace(self.chat, local_tool=True), [])
        self.check(replace(self.chat, capability="shell"), [])

    def test_no_model_calls_or_inventory_probes(self):
        with patch("wayne.brain.generate") as generate, patch("httpx.get") as probe, \
                patch("wayne.providers.codex_chat.open_server") as server:
            self.check(self.chat, self.ready)
            self.assertFalse(generate.called or probe.called or server.called)
