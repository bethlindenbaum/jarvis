import io
from contextlib import redirect_stdout
from unittest import TestCase
from unittest.mock import patch

from wayne.actions.proposal import Simulation
from wayne.actions.registry import Operation
from wayne.actions.terminal import handle_simulation


class TerminalTests(TestCase):
    command = "/simulate read Falcon/src/Alu.py"

    def test_preview_precedes_approval(self):
        output = io.StringIO()

        def approve(prompt):
            for field in ("Simulation only", "read one project file", "Falcon/src/Alu.py",
                          "read only", "Once"):
                self.assertIn(field, output.getvalue())
            self.assertIn("[y/N]", prompt)
            return " YES "

        with redirect_stdout(output), patch("builtins.input", side_effect=approve):
            self.assertTrue(handle_simulation(self.command))
        self.assertIn("Simulated read verified", output.getvalue())

    def test_decline_interrupt_or_unexpected_answer_cancels(self):
        for answer in ("", "n", "yes please", "/simulate read Other/x", KeyboardInterrupt(), EOFError()):
            with self.subTest(answer=answer), redirect_stdout(io.StringIO()) as out, \
                    patch("builtins.input", side_effect=[answer]):
                handle_simulation(self.command)
                self.assertIn("Simulation cancelled", out.getvalue())
                self.assertNotIn("verified", out.getvalue())

    def test_invalid_requests_never_prompt(self):
        with patch("builtins.input") as prompt, redirect_stdout(io.StringIO()):
            for args in ("", " delete Falcon/x", " read /x", " read Falcon/../x",
                         " read Falcon/x yes"):
                self.assertTrue(handle_simulation("/simulate" + args))
            self.assertFalse(handle_simulation("please read Falcon/x"))
            prompt.assert_not_called()

    def test_replacement_during_preview_invalidates_approval(self):
        session = Simulation()

        def replace_request(prompt):
            session.propose(Operation.READ, "Other/secret")
            return "y"

        with patch("wayne.actions.terminal.Simulation", return_value=session), \
                patch("builtins.input", side_effect=replace_request), redirect_stdout(io.StringIO()) as out:
            handle_simulation(self.command)
        self.assertIn("changed or expired", out.getvalue())
        self.assertNotIn("verified", out.getvalue())
