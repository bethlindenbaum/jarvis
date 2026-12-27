import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wayne import brain
from wayne.memory import database
from wayne.memory.memory_selector import select_memory
from wayne.memory.saved_context import retrieve


class SelectorTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("wayne.memory.database.DATABASE_PATH", Path(folder) / "sample.db"))
        db = database.connect_database()
        database.create_memories_table(db)
        database.save_memory(db, "preference", "favorite_animal", "a turtle")
        database.save_memory(db, "preference", "favorite_number", "1739")
        database.save_memory(db, "project", "current_project", "Building Wayne")
        db.close()

    @patch("wayne.brain.generate")
    def test_title_is_data_not_a_fixed_question(self, generate):
        for question in ("Who is building Wayne?", "Who is working on Building Wayne?"):
            _, notes = retrieve(question, None, {})
            self.assertIn("Building Wayne", notes)
            self.assertNotIn("1739", notes)
        db = database.connect_database()
        database.update_memory(db, "project", "current_project", "Copper Finch")
        db.close()
        self.assertIn("Copper Finch", retrieve("Tell me about Copper Finch.", None, {})[1])
        self.assertEqual(retrieve("Explain CPUs", None, {}), (None, ""))
        generate.assert_not_called()

    @patch("wayne.brain.generate")
    def test_selected_value_comes_from_storage(self, generate):
        generate.return_value = brain.Reply('{"id":1}', (100, 4), False)
        _, notes = retrieve("Which animal do I like best?", None, {})
        self.assertEqual(generate.call_args.kwargs["purpose"], "memory")
        self.assertIn("a turtle", notes)
        self.assertNotIn("1739", notes)
        self.assertNotIn("Building Wayne", notes)
        self.assertNotIn("a turtle", str(generate.call_args))
        self.assertNotIn("1739", str(generate.call_args))
        _, notes = retrieve("Which animal do I like best?", None, {"animal": "a dog"})
        self.assertIn("a dog", notes)

    @patch("wayne.brain.generate")
    def test_abstain_on_invalid_or_failed_selection(self, generate):
        for raw in ('{"id":0}', '{"id":true}', '{"id":99}', '[]', 'invalid'):
            generate.return_value = brain.Reply(raw, (100, 4), False)
            self.assertIsNone(select_memory("What am I making?", {1: "current project"}))
        generate.side_effect = brain.ModelError("offline")
        self.assertEqual(retrieve("What am I making?", None, {}), (None, ""))
