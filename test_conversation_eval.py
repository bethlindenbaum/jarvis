import io
import json
import unittest
from unittest.mock import patch

import database
from brain import Reply
from evaluate_conversation import run, SCENARIOS


class ConversationEvalTests(unittest.TestCase):
    def test_terminal_replay_isolated(self):
        out = io.StringIO()
        original = database.DATABASE_PATH
        requests = []

        def generate(messages, **options):
            self.assertNotEqual(original, database.DATABASE_PATH)
            requests.append(messages)
            return Reply("Example answer", (30, 4), False)

        with patch("brain.generate", side_effect=generate):
            run("ollama", out)
        self.assertEqual(database.DATABASE_PATH, original)
        rows = list(map(json.loads, out.getvalue().splitlines()))
        self.assertEqual(len(rows), sum(map(len, SCENARIOS.values())))
        self.assertEqual([len(m) for m in requests], [2, 4, 6, 8, 2, 4, 6, 2, 4, 6, 8])
        self.assertTrue(all(row["answer"] == "Example answer" for row in rows))

    def test_failed_switch_stops_without_local_fallback(self):
        with patch("codex_chat.STARTER") as starter, patch("brain.generate") as generate:
            starter.is_file.return_value = False
            with self.assertRaisesRegex(RuntimeError, "Unexpected prompt"):
                run("codex", io.StringIO())
            generate.assert_not_called()
