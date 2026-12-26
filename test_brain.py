import io
import runpy
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import brain
import config
import memory


class BrainTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("session_summary.save_session"))

    def test_chat_and_summary_share_provider(self):
        fake = Mock()
        fake.input_bound.side_effect = lambda text: len(text) + 10
        fake.generate.side_effect = [
            brain.Reply("Hi", (20, 1), False),
            brain.Reply('{"project_name":"Kite"}', (60, 8), False),
        ]
        with patch.dict(brain.PROVIDERS, {"test": fake}), \
                patch.object(config, "PROVIDER", "test"), \
                patch.object(config, "MODEL", "test-model"), \
                patch("builtins.input", side_effect=["hello", "exit"]), \
                redirect_stdout(io.StringIO()):
            state = runpy.run_path(str(Path(__file__).with_name("main.py")))
            notes = memory.update_summary("", [
                {"role": "user", "content": "My project is Kite."},
                {"role": "assistant", "content": "OK"},
            ], [30])
        self.assertEqual(state["last_usage"], (20, 1))
        self.assertEqual(state["messages"][-1]["content"], "Hi")
        self.assertIn("Kite", notes)
        chat, summary = fake.generate.call_args_list
        self.assertFalse(chat.kwargs["structured"])
        self.assertTrue(summary.kwargs["structured"])
        self.assertEqual(summary.kwargs["max_tokens"], config.SUMMARY_LIMIT)
        self.assertEqual(chat.kwargs["max_tokens"], config.REPLY_RESERVE)
        for call in (chat, summary):
            self.assertEqual(call.kwargs["model"], "test-model")
        fake.input_bound.assert_called()

    def test_error_preserves_history(self):
        with patch("ollama.chat", side_effect=ConnectionError("offline")), \
                patch("builtins.input", side_effect=["hello", "exit"]), \
                redirect_stdout(io.StringIO()):
            state = runpy.run_path(str(Path(__file__).with_name("main.py")))
        self.assertEqual(len(state["messages"]), 1)
        self.assertIsNone(state["last_context"])

    def test_model_override_and_truncation(self):
        with patch("ollama.chat", return_value={
            "message": {"content": "partial"}, "done_reason": "length",
        }) as chat:
            reply = brain.generate([], model="alternative", benchmark=True)
        self.assertEqual(chat.call_args.kwargs["model"], "alternative")
        self.assertTrue(reply.truncated)
        self.assertEqual(reply.usage, (None, None))

    def test_unknown_provider_never_falls_back(self):
        with patch.object(config, "PROVIDER", "missing"):
            with self.assertRaises(brain.ModelError):
                brain.generate([])
