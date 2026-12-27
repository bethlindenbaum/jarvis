import io
import runpy
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from wayne.memory.memory import recall_message


class RecallTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("wayne.memory.session_summary.save_session"))
        self.history = [
            {"role": "system", "content": "instructions"},
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "Hello, Beth. How’s it going?"},
            {"role": "user", "content": "My favorite color is blue."},
            {"role": "assistant", "content": "Got it."},
        ]

    def test_speakers(self):
        for question in ("What was my first message?", "What was the first thing I said?"):
            self.assertEqual(recall_message(question, self.history, False), "You said: “hello”")
        self.assertEqual(recall_message("What was the first thing you said?", self.history, False),
                         "I said: “Hello, Beth. How’s it going?”")
        self.assertTrue(recall_message('Who said "hello", you or me?', self.history, False).startswith("You said"))
        self.history.append({"role": "assistant", "content": "Hello"})
        self.assertIn("both", recall_message("Who said “hello”?", self.history, False))

    def test_missing_evidence(self):
        for question in ("What did I say first?", 'Did you say "Calibrated. You?"?'):
            self.assertIn("can't verify", recall_message(question, self.history[3:], True))
        self.assertEqual(recall_message("What did you just say?", self.history, True), "I said: “Got it.”")
        self.assertIsNone(recall_message("What is my favorite color?", self.history, False))

    def test_loop(self):
        lines = ["hello", "what was my first message?", "what did you say first?",
                 '/clear', 'who said "hello"?', "exit"]
        out = io.StringIO()
        with patch("builtins.input", side_effect=lines), redirect_stdout(out), \
                patch("ollama.chat", return_value={"message": {"content": "Hi Beth"}}) as chat:
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        self.assertEqual(chat.call_count, 1)
        self.assertIn("You said: “hello”", out.getvalue())
        self.assertIn("I said: “Hi Beth”", out.getvalue())
        self.assertIn("can't verify", out.getvalue())
        self.assertFalse(state["history_trimmed"])
