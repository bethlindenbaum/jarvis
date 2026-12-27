"""Run from JARVIS with: python -m unittest -v tests.test_rolling_memory

The live test uses the configured local Ollama model in a fresh session.
"""
import io
import json
import runpy
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import ollama
from wayne.memory import memory
from personality import SYSTEM_PROMPT


class RollingMemoryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("wayne.memory.session_summary.save_session"))

    def test_merge_notes(self):
        first = memory.merge_notes("", '{"project_name":"Kite","favorite_color":"red"}')
        self.assertEqual(memory.merge_notes(first, "{}"), first)
        updated = memory.merge_notes(first, '{"Favorite color":"gold"}')
        self.assertEqual(json.loads(updated), {"project_name": "Kite", "favorite_color": "gold"})
        for bad in ("[]", "invalid", '{"project_name":null}'):
            with self.assertRaises(ValueError):
                memory.merge_notes(first, bad)
        with self.assertRaises(ValueError):
            memory.merge_notes(first, json.dumps({"detail": "x" * 300, "other": "ok"}))

    def test_window_boundary(self):
        # Exercise the real budget independently of model output length.
        base = memory.input_bound(SYSTEM_PROMPT) + memory.SUMMARY_SPACE
        room = memory.INPUT_BUDGET - base - memory.input_bound("next")
        for extra, expected in [(0, 0), (1, 1)]:
            with self.subTest(extra=extra):
                self.assertEqual(memory.select_window(
                    base, [100, room - 100 + extra], "next", "next", None
                ), expected)

    @patch("wayne.memory.saved_context.retrieve", return_value=(None, ""))
    def test_live_conversation(self, _retrieve):
        # Generate real token pressure with repetitive, unimportant test data.
        # The normal window selector, model and reply settings stay in effect.
        pad = "Ignore this filler: " + "1+" * 745 + "\n"
        self.enterContext(patch("wayne.memory.database.remember_new"))
        inputs = [
            "My project is called Finch. My favorite color is blue.",
            pad + "Reply only OK.",
            pad + "Reply only OK.",
            "Correction: my favorite color is now green.",
            pad + "Reply only OK.",
            pad + "Reply only OK.",
            "What is the capital of France?",
            # Paraphrase to exercise the model and summary, not local lookup.
            "Which color did I say I prefer now?",
            "What is my project's name?",
            "/clear", "/history", "/context", "/tokens", "exit",
        ]
        replies, summaries, contexts = [], [], []
        chat = ollama.Client.chat
        merge = memory.merge_notes
        requests = []

        def record_merge(previous, changes):
            notes = merge(previous, changes)
            summaries.append((requests[-1], notes))
            return notes

        def record(client, **kwargs):
            result = chat(client, **kwargs)
            messages = kwargs["messages"]
            text = result["message"]["content"]
            if messages[0]["content"] == memory.SUMMARY_PROMPT:
                requests.append(messages[1]["content"])
            else:
                contexts.append(messages)
                replies.append(text)
            return result

        output = io.StringIO()
        with patch("builtins.input", side_effect=inputs), redirect_stdout(output), \
                patch.object(memory, "merge_notes", side_effect=record_merge), \
                patch.object(ollama.Client, "chat", record), \
                closing(ollama.Client()) as client, patch.object(ollama, "chat", client.chat):
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))

        self.assertEqual(len(replies), 9, output.getvalue())
        self.assertNotIn("Memory unchanged", output.getvalue())
        for index, (_, notes) in enumerate(summaries, 1):
            print(f"Summary {index}: {notes[:300]}")
        with self.subTest(check="automatic and repeated summaries"):
            self.assertGreaterEqual(output.getvalue().count("Older exchanges summarized:"), 2)
            self.assertGreaterEqual(len(summaries), 2)
            self.assertIn("finch", summaries[0][0].lower())
            self.assertIn("blue", summaries[0][0].lower())
            for (_, previous), (request, _) in zip(summaries, summaries[1:]):
                self.assertIn(previous.strip(), request)
        with self.subTest(check="facts survive after original messages leave"):
            prompt = contexts[6]
            self.assertIn("Earlier conversation summary", prompt[1]["content"])
            notes = prompt[1]["content"].lower()
            for item in prompt[2:]:
                self.assertNotRegex(item["content"].lower(), r"finch|green|blue")
            self.assertIn("finch", notes)
            self.assertIn("finch", replies[8].lower())
        with self.subTest(check="correction replaces outdated preference"):
            self.assertIn("green", contexts[6][1]["content"].lower())
            self.assertNotIn("blue", contexts[6][1]["content"].lower())
            self.assertIn("green", replies[7].lower())
            self.assertNotIn("blue", replies[7].lower())
        with self.subTest(check="unrelated question"):
            self.assertIn("paris", replies[6].lower())
            self.assertNotRegex(replies[6].lower(), r"finch|green|blue")
        with self.subTest(check="clear"):
            self.assertEqual(state["summary"], "")
            self.assertEqual(state["messages"], [{"role": "system", "content": SYSTEM_PROMPT}])
            self.assertEqual(state["exchange_costs"], [])
            self.assertIsNone(state["last_context"])
            self.assertIsNone(state["last_usage"])
        print(f"Summary calls: {len(summaries)}. Final replies: {replies[-3:]}")


if __name__ == "__main__":
    unittest.main()
