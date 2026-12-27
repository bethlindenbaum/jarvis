import io
from contextlib import redirect_stdout
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from wayne.actions.history import ActionHistory
from wayne.actions.registry import lookup, Operation
from wayne.actions.terminal import handle_simulation


class HistoryTests(TestCase):
    def setUp(self):
        self.history = ActionHistory()

    def command(self, text, *answers):
        with redirect_stdout(io.StringIO()) as output, patch("builtins.input", side_effect=answers):
            self.assertTrue(handle_simulation(text, self.history))
        return output.getvalue()

    def test_only_validated_metadata_survives(self):
        read = "/simulate read Falcon/src/alu.py"
        self.command(read, "yes")
        self.command(read, "secret reply")
        self.command(read, KeyboardInterrupt())
        self.command("/simulate read Falcon/missing", "y")
        self.command("/simulate read ../invalid")
        self.command("/simulate write Falcon/invalid")
        log = self.command("/actions")
        self.assertIn("approved | simulated", log)
        self.assertIn("declined | denied", log)
        self.assertIn("cancelled | denied", log)
        self.assertIn("approved | not found", log)
        for text in ("def add8", "secret reply", "invalid"):
            self.assertNotIn(text, log)
            self.assertNotIn(text, repr(self.history._entries))

    def test_faults_do_not_retain_diagnostics(self):
        spec = lookup(Operation.READ)
        for stage in ("simulate", "verify"):
            broken = replace(spec, **{stage: Mock(side_effect=RuntimeError("sensitive"))})
            with patch("wayne.actions.proposal.lookup", return_value=broken):
                self.command("/simulate read Falcon/README.md", "y")
        log = self.command("/actions")
        self.assertIn("approved | simulation failed", log)
        self.assertIn("approved | unverified simulation", log)
        self.assertNotIn("sensitive", log)
        self.assertNotIn("# Falcon", repr(self.history._entries))

    def test_limit_and_explicit_clear(self):
        for i in range(51):
            self.command(f"/simulate read Test/{i}.py", "n")
        self.command("/actions clear extra")
        log = self.command("/actions")
        self.assertEqual(log.count("declined | denied"), 50)
        self.assertNotIn("Test/0.py", log)
        self.assertLess(log.index("Test/1.py"), log.index("Test/50.py"))
        self.command("/actions clear")
        self.assertIn("No simulated actions", self.command("/actions"))
