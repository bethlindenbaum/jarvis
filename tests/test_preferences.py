import io
import runpy
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from wayne.memory import memory
from wayne.memory.preferences import Preferences


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("wayne.memory.session_summary.save_session"))
        self.enterContext(patch("wayne.memory.database.remember_new"))
        path = self.enterContext(patch("wayne.memory.database.DATABASE_PATH"))
        path.exists.return_value = False

    def test_both_terminal_sessions(self):
        lines = [
            "hello", "what is my favirite color", "it is blue",
            "what is my favorite color", "/clear",
            "hello", "good how are you", "good. do you know my favorite color",
            "it is blue", "what is my favorite number", "it is 17",
            "explain transistors to me", "what is my favorite color",
            "what is my favorite number", "i told you my favorite color", "exit",
        ]
        out = io.StringIO()
        with patch("builtins.input", side_effect=lines), redirect_stdout(out), \
                patch("ollama.chat", return_value={"message": {"content": "Deep blue."}}):
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        self.assertEqual(out.getvalue().count("don't have a confirmed favorite color"), 2)
        self.assertEqual(out.getvalue().count("Wayne: blue\n"), 3)
        self.assertIn("Wayne: 17\n", out.getvalue())
        self.assertEqual(state["preferences"].facts, {"color": "blue", "number": "17"})

    def test_lead_ins_and_corrections(self):
        p = Preferences()
        self.assertEqual(p.observe("Hey, do you remember what my favourite colour is?"), "color")
        p.observe("It's deep blue.")
        self.assertEqual(p.facts["color"], "deep blue")
        p.observe("Actually, my favorite color is green.")
        p.observe("Good! What's my favrotie ice cream flavor?")
        p.observe("It’s mint chip.")
        self.assertEqual(p.facts, {"color": "green", "ice cream flavor": "mint chip"})

    def test_ambiguous_answers_and_stale_context(self):
        for text in ("It is blue?", "It's probably blue.", "Actually, I don't know."):
            p = Preferences()
            p.observe("What's my favorite color?")
            p.observe(text)
            p.observe("It is 17.")
            self.assertEqual(p.facts, {})
        p.observe("What is my favorite number?")
        p.observe("Let's talk about the weather.")
        p.observe("It is sunny.")
        self.assertEqual(p.facts, {})

    def test_guesses_and_questions_are_not_evidence(self):
        p = Preferences()
        for text in ("My favorite color is blue?", 'You said "my favorite color is blue".',
                     "Do you know my favorite color?", "how did you know that"):
            p.observe(text)
        self.assertEqual(p.facts, {})

    def test_update(self):
        p = Preferences()
        p.observe("My favorite color is deep blue.")
        self.assertEqual(p.observe("What's my favorite color?"), "color")
        p.observe("i told you it is just blue")
        p.observe("what is my favorite number")
        p.observe("it is 17")
        self.assertEqual(p.facts, {"color": "blue", "number": "17"})

    def test_no_assistant_claims_in_summary_input(self):
        turns = [{"role": "user", "content": "hello"},
                 {"role": "assistant", "content": "Your favorite color is deep blue."}]
        with patch("wayne.brain.OllamaProvider._local_client") as local:
            call = local.return_value.chat
            call.return_value = {"message": {"content": "{}"}}
            self.assertEqual(memory.update_summary("", turns, [40]), "")
        self.assertNotIn("deep blue", call.call_args.kwargs["messages"][1]["content"])

    def test_chat(self):
        lines = ["hello", "do you know my favorite color", "it is blue",
                 "what is my favorite color", "explain in 3 paragraphs",
                 "/clear", "what is my favorite color", "exit"]
        out = io.StringIO()
        with patch("builtins.input", side_effect=lines), redirect_stdout(out), \
                patch("ollama.chat", return_value={"message": {"content": "Deep blue."}}) as chat:
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        self.assertEqual(chat.call_count, 3)
        self.assertEqual(out.getvalue().count("don't have a confirmed favorite color"), 2)
        self.assertIn("Wayne: blue", out.getvalue())
        self.assertEqual(chat.call_args.kwargs["messages"][-1]["content"], lines[4])
        self.assertEqual(state["preferences"].facts, {})
