from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

import config
from wayne.routing.diagnostics import explain, handle_routing
from wayne.routing.eligibility import Eligibility, Reason
from wayne.routing.ranking import Suggestion, Task


class DiagnosticTests(TestCase):
    def setUp(self):
        prefs = replace(config.ROUTING, priority="intelligence", cloud_chat="ordinary_only",
                        ambiguous_provider="codex", casual_chat="local_except_nuanced")
        self.enterContext(patch.object(config, "ROUTING", prefs))

    def show(self, command):
        with redirect_stdout(StringIO()) as out:
            self.assertTrue(handle_routing(command))
        return out.getvalue()

    def test_uncertain_and_private(self):
        with patch("httpx.get") as probe, patch("wayne.brain.generate") as generate, \
                patch("wayne.providers.codex_chat.open_server") as server:
            cloud = self.show("/routing test private-marker")
            local = self.show("/routing private private-marker")
            self.assertIn("Recommendation: Codex", cloud)
            self.assertIn("uncertain", cloud)
            self.assertIn("Recommendation: Ollama", local)
            self.assertIn("local processing required", local)
            self.assertNotIn("private-marker", cloud + local)
            self.assertFalse(probe.called or server.called or generate.called)

    def test_demo_includes_handoff_and_restricted_context(self):
        demo = self.show("/routing demo")
        self.assertIn("Pause for a context handoff", demo)
        self.assertIn("requires a separate approval flow", demo)
        self.assertIn("Recommendation: None", demo)

    def test_unknown_labels_are_not_rendered(self):
        result = Suggestion("secret-provider", Task.GENERAL, "secret-reason",
                            Eligibility(frozenset(), (("secret-key", Reason.CONSENT),)))
        self.assertNotIn("secret", explain(result))

    def test_invalid_syntax_consumed_locally(self):
        for text in ("/routing", "/routing demo extra", "/routing test", "/routing xyz"):
            self.assertIn("Use /routing", self.show(text))
        self.assertFalse(handle_routing("How does routing work?"))
