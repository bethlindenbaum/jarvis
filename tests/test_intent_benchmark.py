from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from benchmarks import check_intent as check
from wayne.brain import Reply


class IntentBenchmarkTests(TestCase):
    def test_default_replay_is_offline_and_cases_are_disjoint(self):
        self.assertTrue({x[0] for x in check.CASES}.isdisjoint(x[0] for x in check.HOLDOUT))
        with patch("wayne.brain.generate") as model, redirect_stdout(StringIO()):
            check.run()
            check.run(holdout=True)
            model.assert_not_called()

    def test_only_task_and_question_go_to_local_classifier(self):
        with patch("wayne.brain.generate", return_value=Reply('{"intent":"continue"}',
                                                            (1, 1), False)) as model:
            label = check.classify("Please elaborate", check.LESSON)
        self.assertEqual(check.destination(label, check.LESSON), "codex")
        self.assertEqual(model.call_args.kwargs["purpose"], "proposal")
        self.assertNotIn("codex", str(model.call_args.args))
        self.assertIn("teaching", str(model.call_args.args))

    def test_model_cannot_choose_a_provider_or_supply_permissions(self):
        for text in ('{"intent":"codex"}', '{"intent":"simple","approved":true}', 'invalid'):
            with patch("wayne.brain.generate", return_value=Reply(text, (1, 1), False)):
                self.assertEqual(check.classify("synthetic", None), "invalid")
