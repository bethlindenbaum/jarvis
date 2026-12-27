from dataclasses import replace
from unittest import TestCase

import config


class RoutingPreferencesTests(TestCase):
    def test_invalid_values_are_rejected(self):
        for key, value in (("visibility", "sometimes"), ("cloud_chat", True),
                           ("summaries", "always"), ("usage", None)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                replace(config.ROUTING, **{key: value})

    def test_adaptive_needs_reliable_usage_data(self):
        prefs = replace(config.ROUTING, usage="adaptive")
        self.assertEqual(prefs.usage_policy(), "moderate")
        self.assertEqual(prefs.usage_policy(reliable_allowance=True), "adaptive")
        self.assertEqual(replace(prefs, usage="economy").usage_policy(), "economy")

    def test_context_categories_are_independent(self):
        prefs = replace(config.ROUTING, saved_preferences="authorized",
                        project_descriptions="ask", summaries="local_only")
        self.assertEqual(prefs.sharing_rule("saved_preferences"), "authorized")
        self.assertEqual(prefs.sharing_rule("project_descriptions"), "ask")
        for category in ("summaries", "credentials", "unknown", "prior_local_turns"):
            self.assertEqual(prefs.sharing_rule(category), "local_only")
        for category in ("file_contents", "private_data", "screen_contents"):
            self.assertEqual(prefs.sharing_rule(category), "ask")
        for category in ("camera", "microphone"):
            self.assertEqual(prefs.sharing_rule(category), "separate_permission")

    def test_cloud_disabled_overrides_sharing_preferences(self):
        prefs = replace(config.ROUTING, cloud_chat="never", summaries="authorized")
        for category in ("persona", "names", "relevant_authorized_turns", "summaries",
                         "file_contents", "microphone", "credentials"):
            self.assertEqual(prefs.sharing_rule(category), "local_only")
