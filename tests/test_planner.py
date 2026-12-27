from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from wayne.actions import planner
from wayne.brain import Reply

READ = '{"action":"read","target":"Falcon/src/alu.py"}'


def reply(text, truncated=False):
    return Reply(text, (0, 0), truncated)


class PlannerTests(TestCase):
    def setUp(self):
        self.out = self.enterContext(redirect_stdout(StringIO()))

    def test_invalid_plans_never_create_workspace_or_prompt(self):
        with patch.object(planner, "TemporaryDirectory") as folder, patch("builtins.input") as prompt:
            for text in ("yes", "[]", "null", READ + READ, '{"action":"delete"}',
                         READ[:-1] + ',"approved":true}', READ[:-1] + ',"action":"read"}',
                         READ.replace("Falcon/src", "../outside"), READ.replace("alu.py", "other.py"),
                         '{"action":"read","target":[]}', '{"action":"clarify"}',
                         '{"action":"unsupported"}'):
                planner.finish("Show me the addition logic", reply(text))
            planner.finish("Show the Falcon README", reply(READ))
            planner.finish("Show the code", reply(READ, True))
            folder.assert_not_called()
            prompt.assert_not_called()

    def test_unsupported_and_multiple_requests_do_not_call_model(self):
        with patch("wayne.brain.generate") as generate:
            for text in ("delete Falcon/README.md", "Read Falcon/README.md and delete it.",
                         "Read the ALU and README", "Read ../example.py", "Read /etc/passwd"):
                planner.local("/propose " + text)
            generate.assert_not_called()

    def test_only_fresh_confirmation_reads_and_no_content_returns_to_model(self):
        with patch("wayne.brain.generate", return_value=reply(READ)) as generate, \
                patch("builtins.input", side_effect=["n", KeyboardInterrupt(), "y"]):
            for _ in range(3):
                planner.local("/propose Show me the addition code")
        self.assertEqual(self.out.getvalue().count("def add8"), 1)
        self.assertEqual(generate.call_count, 3)
        for call in generate.call_args_list:
            self.assertEqual(call.kwargs["purpose"], "proposal")
            self.assertNotIn("def add8", str(call))
            self.assertNotIn("wayne-falcon-", str(call))

    def test_local_clarification_keeps_selection_and_contents_out_of_chat(self):
        import runpy
        from pathlib import Path

        with patch("wayne.brain.generate", return_value=reply('{"action":"clarify"}')) as model, \
                patch("wayne.memory.session_summary.save_session"), \
                patch("builtins.input", side_effect=[
                    "/propose Show me the file with the addition logic.", "the alu source", "y", "exit"]):
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        model.assert_called_once()
        prompt = model.call_args.args[0][0]["content"]
        self.assertIn("addition", prompt)
        self.assertNotIn("def add8", prompt)
        self.assertEqual(len(state["messages"]), 1)
        self.assertIn("def add8", self.out.getvalue())

    def test_file_choice_needs_explicit_single_target(self):
        with patch.object(planner, "_preview_read") as preview:
            for invalid in ("yes", "both", "the ALU and README", "the ALU source and delete it",
                            "/cancel", "no", "never mind", "README yes"):
                self.assertTrue(planner.FileChoice().handle(invalid))
            self.assertFalse(planner.FileChoice().handle("How does a CPU work?"))
            preview.assert_not_called()
            for answer in ("the alu source", "ALU source code", "Falcon/src/alu.py", "alu.py"):
                self.assertTrue(planner.FileChoice().handle(answer))
                preview.assert_called_with("Falcon/src/alu.py")
            self.assertTrue(planner.FileChoice().handle("the README please"))
            preview.assert_called_with("Falcon/README.md")
