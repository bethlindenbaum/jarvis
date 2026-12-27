import io
import runpy
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from wayne import brain
import config
from wayne.memory import memory


class BrainTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("wayne.memory.session_summary.save_session"))

    def test_chat_and_summary_use_separate_providers(self):
        fake = Mock()
        fake.input_bound.side_effect = lambda text: len(text) + 10
        fake.generate.return_value = brain.Reply("Hi", (20, 1), False)
        local = Mock()
        local.input_bound.side_effect = len
        local.generate.return_value = brain.Reply('{"project_name":"Kite"}', (60, 8), False)
        with patch.object(brain, "_MEMORY_PROVIDER", local), \
                patch.dict(brain.PROVIDERS, {"test": fake}), \
                patch.object(config, "PROVIDER", "test"), \
                patch.object(config, "MODEL", "test-model"), \
                patch("builtins.input", side_effect=["hello", "exit"]), \
                redirect_stdout(io.StringIO()):
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
            notes = memory.update_summary("", [
                {"role": "user", "content": "My project is Kite."},
                {"role": "assistant", "content": "OK"},
            ], [30])
        self.assertEqual(state["last_usage"], (20, 1))
        self.assertEqual(state["messages"][-1]["content"], "Hi")
        self.assertIn("Kite", notes)
        fake.generate.assert_called_once()
        local.generate.assert_called_once()
        chat, summary = fake.generate.call_args, local.generate.call_args
        self.assertFalse(chat.kwargs["structured"])
        self.assertTrue(summary.kwargs["structured"])
        self.assertEqual(summary.kwargs["max_tokens"], config.SUMMARY_LIMIT)
        self.assertEqual(chat.kwargs["max_tokens"], config.REPLY_RESERVE)
        self.assertEqual(chat.kwargs["model"], "test-model")
        self.assertEqual(summary.kwargs["model"], config.MEMORY_MODEL)
        local.input_bound.assert_called()
        fake.input_bound.assert_called()

    def test_error_preserves_history(self):
        with patch("ollama.chat", side_effect=ConnectionError("offline")), \
                patch("builtins.input", side_effect=["hello", "exit"]), \
                redirect_stdout(io.StringIO()):
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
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

    @patch("ollama.Client")
    @patch("httpx.get")
    def test_memory_rejects_missing_and_remote_models(self, get, client):
        for models in ([], [{"model": config.MEMORY_MODEL, "remote_host": "remote"}],
                       [{"model": config.MEMORY_MODEL, "remote_model": "alias"}]):
            get.return_value.json.return_value = {"models": models}
            with self.assertRaises(brain.ModelError):
                brain.generate([], purpose="memory")
        client.assert_not_called()

    @patch("ollama.chat")
    @patch("ollama.Client")
    @patch("httpx.get")
    def test_local_failure_never_retries_through_chat(self, get, client, chat):
        get.return_value.json.return_value = {"models": [{"model": config.MEMORY_MODEL}]}
        client.return_value.chat.side_effect = ConnectionError("offline")
        with self.assertRaises(brain.ModelError):
            brain.generate([], purpose="memory", model="other")
        client.assert_called_once_with(host="http://127.0.0.1:11434", trust_env=False,
                                       follow_redirects=False, timeout=None)
        self.assertEqual(client.return_value.chat.call_args.kwargs["model"], config.MEMORY_MODEL)
        client.return_value.close.assert_called_once()
        chat.assert_not_called()
