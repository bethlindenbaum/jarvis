import json
from pathlib import Path
import tempfile
import unittest

from benchmarks.benchmark_cases import CASES
from benchmarks.evaluate_routing import compare, suggest, SUITES


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.both = dict(allowed=("ollama", "codex"), available=("ollama", "codex"))
        self.prompts = {case.name: case.prompt for case in CASES}

    def test_context_overrides_length_and_keywords(self):
        for text in ("why?", "Actually, I meant 255 + 1", "just a hint", "hello"):
            self.assertEqual(suggest(text, active="codex", **self.both), "codex")
        for name in ("debug", "depth", "trace"):
            text = self.prompts[name]
            self.assertEqual(suggest(text, **self.both), "codex")
            self.assertEqual(suggest(text, active="ollama", **self.both), "ollama")

    def test_permissions_and_unavailability(self):
        text = self.prompts["debug"]
        self.assertEqual(suggest(text, local_only=True, **self.both), "ollama")
        self.assertEqual(suggest(text, active="codex", local_only=True, **self.both), "pause")
        self.assertEqual(suggest(text, active="ollama", allowed=("codex",),
                                 available=("codex",)), "pause")
        self.assertEqual(suggest(text, active="codex", allowed=("codex",),
                                 available=("ollama",)), "pause")
        self.assertEqual(suggest("yes, use codex", available=("codex",)), "pause")
        self.assertEqual(suggest(text, local_only=True, allowed=("codex",),
                                 available=("codex",)), "pause")

    def test_local_and_action_boundaries(self):
        for kind, text, expected in (("command", "/clear", "local"),
                                     ("memory", self.prompts["ownership"], "local"),
                                     ("action", self.prompts["approval"], "review"),
                                     ("unknown", "Open the schematic", "review")):
            self.assertEqual(suggest(text, active="codex", kind=kind, **self.both), expected)

    def test_casual_openers_miss_later_tasks_without_splicing(self):
        with tempfile.TemporaryDirectory() as folder:
            for suite in ("baseline", "naturalness"):
                paths = []
                for provider in ("ollama", "codex"):
                    path = Path(folder) / provider
                    paths.append(path)
                    path.write_text("".join(json.dumps(dict(provider=provider, trial=1,
                        scenario=name, question=q, seconds=1)) + "\n"
                        for name, turns in SUITES[suite].items() for q, _ in turns))
                results = {r["policy"]: r for r in compare(suite, *paths)
                           if r["scenario"] == "partner"}
                self.assertEqual(results["manual"]["provider"], "codex")
                self.assertEqual(results["predicted"]["provider"], "ollama")
                self.assertEqual(results["predicted"]["samples"], 4)
                with self.assertRaises(ValueError):
                    list(compare(suite, *reversed(paths)))
                paths[0].write_text("")
                with self.assertRaises(ValueError):
                    list(compare(suite, *paths))
