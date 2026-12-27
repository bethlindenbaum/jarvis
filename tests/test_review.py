from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from wayne.actions import review
from wayne.brain import Reply


class ReviewTests(TestCase):
    def report(self, text, truncated=False):
        with redirect_stdout(StringIO()) as out:
            review.report(Reply(text, (1, 1), truncated))
        return out.getvalue()

    def test_equivalent_corrections(self):
        for fix in ("total > 255", "total >= 256"):
            out = self.report('{"first_carry":255,"fix":"' + fix + '"}')
            self.assertIn("original fails 256 of 65,536", out)
            self.assertIn("All 65,536 pairs pass", out)

    def test_independent_diagnosis_and_correction_checks(self):
        out = self.report('{"first_carry":256,"fix":"total >= 256"}')
        self.assertIn("256 instead of 255", out)
        self.assertNotIn("Verified suggestion", out)
        out = self.report('{"first_carry":255,"fix":"total >= 255"}')
        self.assertIn("fails 256 pairs", out)
        self.assertNotIn("Verified suggestion", out)

    def test_bad_outputs_never_report_success(self):
        good = '{"first_carry":255,"fix":"total > 255"}'
        for text in ("not JSON", "[]", good + good, good.replace("255,", "true,"),
                     good.replace("total > 255", "print('untrusted')"),
                     good.replace("255,", '255,"first_carry":255,'),
                     good[:-1] + ',"approved":true}'):
            out = self.report(text)
            self.assertIn("Unverified", out)
            self.assertNotIn("untrusted", out)
        self.assertIn("Unverified", self.report(good, True))

    def test_decline_or_interrupt_keeps_contents_local(self):
        for answers in (["n"], ["y", "n"], ["y", KeyboardInterrupt()], [EOFError()]):
            with patch("builtins.input", side_effect=answers), patch("wayne.brain.generate") as model, \
                    redirect_stdout(StringIO()) as out:
                review.local("/review falcon")
                model.assert_not_called()
                self.assertEqual(review._DEMO in out.getvalue(), len(answers) == 2)

    def test_no_arbitrary_targets_or_changed_content(self):
        with patch("builtins.input") as prompt:
            self.assertIsNone(review.prepare("/review private/project.py", "test"))
            prompt.assert_not_called()
        with patch.object(review.Workspace, "read_local", return_value="private content"), \
                patch("builtins.input", return_value="yes") as prompt, redirect_stdout(StringIO()) as out:
            self.assertIsNone(review.prepare("/review falcon", "test"))
            prompt.assert_called_once()
            self.assertNotIn("private content", out.getvalue())
