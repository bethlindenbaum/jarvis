import io
import json
import unittest
from unittest.mock import patch

from wayne.memory import database
from wayne.brain import Reply
from benchmarks.evaluate_conversation import run, SCENARIOS


class ConversationEvalTests(unittest.TestCase):
    def test_terminal_replay_isolated(self):
        out = io.StringIO()
        original = database.DATABASE_PATH
        requests = []

        def generate(messages, **options):
            self.assertNotEqual(original, database.DATABASE_PATH)
            requests.append(messages)
            return Reply("Example answer", (30, 4), False)

        with patch("wayne.brain.generate", side_effect=generate):
            run("ollama", out)
        self.assertEqual(database.DATABASE_PATH, original)
        rows = list(map(json.loads, out.getvalue().splitlines()))
        self.assertEqual(len(rows), sum(map(len, SCENARIOS.values())))
        self.assertEqual([len(m) for m in requests], [2, 4, 6, 8, 2, 4, 6, 2, 4, 6, 8])
        self.assertTrue(all(row["answer"] == "Example answer" for row in rows))

    def test_failed_switch_stops_without_local_fallback(self):
        with patch("wayne.providers.codex_chat.STARTER") as starter, patch("wayne.brain.generate") as generate:
            starter.is_file.return_value = False
            with self.assertRaisesRegex(RuntimeError, "Unexpected prompt"):
                run("codex", io.StringIO())
            generate.assert_not_called()

    def test_teaching_continuity_and_trial_reset(self):
        from benchmarks.evaluate_conversation import TEACHING
        from personality import SYSTEM_PROMPT
        requests = []

        def generate(messages, **options):
            requests.append(messages)
            return Reply("Teacher reply", (40, 5), False)

        out = io.StringIO()
        with patch("wayne.brain.generate", side_effect=generate):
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
        from tests.test_provider_switch import source
        from benchmarks.evaluate_conversation import TEACHING
        from personality import PERSONALITY, COMMUNICATION, CODEX_STYLE
        from unittest.mock import AsyncMock
        from wayne.providers import codex_chat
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
            header, dialogue = args["prompt"].split("\n", 1)
            self.assertEqual(header.count(CODEX_STYLE), 1)
            self.assertNotIn(CODEX_STYLE, dialogue)
            prompts.append(json.loads(dialogue))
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
        with patch("wayne.brain.generate", side_effect=replies):
            run("ollama", out, {"lesson": [("explain", ""), ("continue", "")]})
        rows = list(map(json.loads, out.getvalue().splitlines()))
        self.assertEqual([(r["answer"], r["truncated"]) for r in rows],
                         [("partial", True), ("complete", False)])

    def test_naturalness_resets_between_scenarios_and_trials(self):
        from benchmarks.evaluate_conversation import NATURALNESS
        out = io.StringIO()
        with patch("wayne.brain.generate", return_value=Reply("Hi!", (10, 2), False)) as generate:
            for trial in (1, 2):
                run("ollama", out, NATURALNESS, trial)
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(rows), 24)
        self.assertEqual([len(c.args[0]) for c in generate.call_args_list], [2, 4, 6, 8] * 6)
        self.assertEqual([r["question"] for r in rows[:3]], ["hello"] * 3)
        self.assertEqual([r["trial"] for r in rows], [1] * 12 + [2] * 12)

    def test_style_counts_once_per_reply(self):
        from benchmarks.evaluate_conversation import style_counts
        with patch("benchmarks.evaluate_conversation.USER_NAME", "Beth"):
            counts = style_counts([dict(answer="Beth? BETH?", truncated=False),
                                   dict(answer="Bethany replied.", truncated=True)])
        self.assertEqual(counts, dict(replies=2, name_mentions=1, questions=1,
                                      median_words=2, cutoffs=1))

    def test_refinement_identity_is_a_fresh_conversation(self):
        from benchmarks.evaluate_conversation import REFINEMENT
        out = io.StringIO()
        with patch("wayne.brain.generate", return_value=Reply("Example", (10, 2), False)) as generate:
            run("ollama", out, REFINEMENT)
        self.assertEqual(generate.call_count, 22)
        self.assertEqual([len(call.args[0]) for call in generate.call_args_list],
                         [2, 4, 6, 8] * 3 + list(range(2, 17, 2)) + [2, 4])
        self.assertEqual(generate.call_args.args[0][1]["content"], "Who am I?")

    def test_false_status_after_fact_is_not_replayed(self):
        out = io.StringIO()
        raw = "The Moon is a natural satellite.\n\nI saved that to your memory."
        with patch("wayne.brain.generate", side_effect=[
                Reply(raw, (40, 12), False), Reply("Example", (60, 1), False)]) as generate:
            run("ollama", out, {"status": [("Is the moon a planet?", ""), ("Why?", "")]})
        self.assertNotIn("I saved that", out.getvalue())
        self.assertNotIn("I saved that", str(generate.call_args))
