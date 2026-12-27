import io
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from wayne import brain
from wayne.memory import database
from wayne.memory import session_summary as recap


def reply(text, truncated=False):
    return brain.Reply(text, (40, 10), truncated)


class SessionSummaryTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(folder) / "sample.db"
        self.enterContext(patch("wayne.memory.database.DATABASE_PATH", path))
        self.model = self.enterContext(patch("wayne.brain.generate"))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def test_recap_requests_local_processing(self):
        self.model.return_value = reply('{"summary":"Working on Kite."}')
        recap.save_session("", [{"role": "user", "content": "My project is Kite."}])
        self.assertEqual(self.model.call_args.kwargs["purpose"], "memory")

    def chat(self, *lines):
        with patch("builtins.input", side_effect=[*lines, "exit"]):
            return runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))

    def test_restart_and_isolation(self):
        self.model.side_effect = [
            reply("Invented assistant detail"), reply('{"summary":"Next: test carry."}'),
            reply("Carry testing is next.")]
        self.chat("Next I will test carry.")
        self.assertNotIn("Invented assistant detail", str(self.model.call_args))
        self.chat("/summary", "Where did we leave off? Suggest a test.")
        self.assertIn("Next: test carry.", self.output.getvalue())
        self.assertIn("Next: test carry.", self.model.call_args.args[0][-1]["content"])
        self.assertEqual(self.model.call_count, 3)
        self.assertEqual(recap.load_session()[1], "Next: test carry.")
        with database.connect_database() as db:
            self.assertEqual(database.list_memories(db), [])
        db.close()

    def test_clear_and_unrelated_chat(self):
        self.model.side_effect = [reply("OK"), reply('{"summary":"Previous work"}'),
                                  reply("New topic"), reply("Hi")]
        self.chat("I designed an ALU.")
        self.chat("Explain CPUs", "/clear", "hi")
        self.assertNotIn("Previous work", str(self.model.call_args_list[2:]))
        self.assertEqual(recap.load_session()[1], "Previous work")
        self.chat("/summary")
        self.assertEqual(self.model.call_count, 4)

    def test_bad_summary_preserves_previous(self):
        turns = [{"role":"user", "content":"I chose Finch."}]
        self.model.return_value = reply('{"summary":"Finch"}')
        recap.save_session("older notes", turns)
        self.assertIn("older notes", str(self.model.call_args))
        for bad in [reply("invalid"), reply('{"summary":""}'), reply("{}", True),
                    brain.ModelError("offline")]:
            self.model.side_effect = [bad]
            recap.save_session("", turns)
            self.assertEqual(recap.load_session()[1], "Finch")

    def test_no_history(self):
        self.chat("/summary", "Where did we leave off? Suggest a test.")
        self.model.assert_not_called()
        self.assertFalse(database.DATABASE_PATH.exists())
