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

    def test_teaching_continuity_and_trial_reset(self):
        from evaluate_conversation import TEACHING
        from personality import SYSTEM_PROMPT
        requests = []

        def generate(messages, **options):
            requests.append(messages)
            return Reply("Teacher reply", (40, 5), False)

        out = io.StringIO()
        with patch("brain.generate", side_effect=generate):
            for trial in (1, 2):
                run("ollama", out, TEACHING, trial)
        rows = list(map(json.loads, out.getvalue().splitlines()))
        self.assertEqual([row["trial"] for row in rows], [1] * 8 + [2] * 8)
        self.assertEqual([len(m) for m in requests], list(range(2, 17, 2)) * 2)
        for messages in requests:
            self.assertEqual(messages[0]["content"], SYSTEM_PROMPT)
        self.assertEqual(requests[7], requests[15])
        self.assertIn("potentially terrible", requests[7][9]["content"])

    def test_codex_teaching_instructions_and_roles(self):
        from test_provider_switch import source
        from evaluate_conversation import TEACHING
        from personality import PERSONALITY, COMMUNICATION
        from unittest.mock import AsyncMock
        import codex_chat
        prompts = []

        async def call(method, **args):
            if method == "thread/resume":
                self.assertIn(PERSONALITY, args["developerInstructions"])
                self.assertIn(COMMUNICATION, args["developerInstructions"])
                return dict(thread=dict(id="starter"), sandbox=dict(type="readOnly", networkAccess=False),
                            approvalPolicy="never", modelProvider="openai", model="synthetic")
            if method == "thread/settings/update":
                return {}
            if method == "thread/read":
                return dict(thread=source())
            self.assertEqual(method, "thread/sample")
            prompts.append(json.loads(args["prompt"].split("\n", 1)[1]))
            return dict(text="Teacher reply", sourceTurnId="seed")

        out = io.StringIO()
        with patch.object(codex_chat, "STARTER") as starter, patch.object(codex_chat, "open_server") as start:
            starter.read_text.return_value = "starter"
            start.return_value.__aenter__.return_value.call = AsyncMock(side_effect=call)
            run("codex", out, TEACHING)
        self.assertEqual([len(p) for p in prompts], list(range(1, 16, 2)))
        self.assertEqual([m["role"] for m in prompts[-1]], ["user", "assistant"] * 7 + ["user"])
        self.assertTrue(all(json.loads(line)["model"] == "synthetic" for line in out.getvalue().splitlines()))

    def test_cutoff_is_recorded_without_losing_next_turn(self):
        out = io.StringIO()
        replies = [Reply("partial", (30, 1024), True), Reply("complete", (40, 2), False)]
        with patch("brain.generate", side_effect=replies):
            run("ollama", out, {"lesson": [("explain", ""), ("continue", "")]})
        rows = list(map(json.loads, out.getvalue().splitlines()))
        self.assertEqual([(r["answer"], r["truncated"]) for r in rows],
                         [("partial", True), ("complete", False)])
