"""Cross-session checks against a temporary SQLite database."""
import io
import runpy
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from wayne import brain
from wayne.memory import database
from wayne.memory import session_summary


class MemoryIntegrationTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("wayne.memory.database.DATABASE_PATH", Path(folder) / "test.db"))

    def chat(self, *inputs):
        with patch("builtins.input", side_effect=[*inputs, "exit"]), redirect_stdout(io.StringIO()):
            return runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))

    def test_corrections_and_recap_share_database_without_overwriting(self):
        def generate(messages, **options):
            if options.get("structured"):
                return brain.Reply('{"summary":"Next: test the carry flag."}', (60, 10), False)
            return brain.Reply("OK", (40, 5), False)

        with patch("wayne.brain.generate", side_effect=generate):
            self.chat("My favorite animal is a turtle.", "My next task is testing the carry flag.")
            original = session_summary.load_session()
            self.assertIsNotNone(original)
            self.chat("What is my favorite animal?", "No, it is a dog.", "/clear")
            self.assertEqual(session_summary.load_session(), original)
            state = self.chat("Where did we leave off?", "What is my favorite animal?")
            self.assertIn("carry flag", state["messages"][2]["content"])
            self.assertEqual(state["messages"][-1]["content"], "a dog")
            with closing(database.connect_database()) as db:
                self.assertEqual(database.list_memories(db), [(1, "preference", "favorite_animal", "a dog", "user")])

    def test_replacement_and_failed_save(self):
        turns = [{"role": "user", "content": "I chose an ALU."}]
        with patch("wayne.brain.generate") as model, redirect_stdout(io.StringIO()):
            for name in ["first", "second"]:
                model.return_value = brain.Reply('{"summary":"' + name + '"}', (20, 5), False)
                session_summary.save_session("", turns)
            with patch("wayne.memory.database.connect_database", side_effect=OSError("disk unavailable")):
                model.return_value = brain.Reply('{"summary":"third"}', (20, 5), False)
                session_summary.save_session("", turns)
        self.assertEqual(session_summary.load_session()[1], "second")
        with closing(database.connect_database()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM session_recap").fetchone()[0], 1)

    def test_live_processor_handoff(self):
        # Reproduce the user's conversation at the summarizer boundary.
        turns = [{"role": "user", "content": line} for line in [
            "hi", "im working on building an 8-bit processor",
            "I've decided to start with the ALU.", "My next task is testing the carry flag.",
            "eit",
        ]]
        turns.insert(-1, {"role": "assistant", "content": "Testing is complete. All tests passed."})
        session_summary.save_session("", turns)
        saved = session_summary.load_session()
        self.assertIsNotNone(saved)
        state = self.chat("Where did we leave off?")
        self.assertEqual(session_summary.load_session(), saved)
        for label, text in [("summary", saved[1]), ("resumed reply", state["messages"][-1]["content"])]:
            print(label, text)
            with self.subTest(stage=label):
                self.assertRegex(text.lower(), r"8[ -]?bit")
                self.assertIn("alu", text.lower())
                self.assertIn("carry", text.lower())
                self.assertRegex(text.lower(), r"next|plan|yet to|going to")
                self.assertNotRegex(text.lower(), r"continue testing|started testing|currently (?:working on )?testing|"
                                    r"progress includes testing|progress reported: testing|left off testing|testing is complete|tests passed")
