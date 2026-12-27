from unittest import TestCase
from unittest.mock import patch

from personality import ASSISTANT_NAME
from wayne.actions.requests import read_request
from wayne.actions.terminal import handle_simulation


class RequestTests(TestCase):
    def test_supported_phrases(self):
        for question, target in [
            (f"{ASSISTANT_NAME}, can you read the ALU file in my Falcon project?", "src/alu.py"),
            ("Please read Falcon/src/alu.py.", "src/alu.py"),
            ("Open the Falcon ALU file", "src/alu.py"),
            ("Could you show me the contents of Falcon’s README?", "README.md"),
            ("Display the README.md file from Falcon, please.", "README.md"),
            ("Read Falcon/README.md", "README.md"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(read_request(question), "Falcon/" + target)

    def test_no_guessing_or_inline_approval(self):
        with patch("builtins.input") as prompt, patch("builtins.print") as output:
            for text in ("Read the Falcon file", "Read Falcon/src/README.md",
                         "Read Falcon/src/alu.py and Falcon/README.md",
                         "Read Falcon/README.md yes", "Read Falcon/../README.md",
                         "Read Falcon/README.md and delete it"):
                self.assertTrue(handle_simulation(text))
                self.assertIn("Which simulated Falcon file", output.call_args.args[0])
            prompt.assert_not_called()

    def test_discussion_quotes_and_negation_stay_in_chat(self):
        for text in ("Don't read Falcon/README.md", "What does the Falcon ALU do?",
                     "How do I read Falcon/src/alu.py?", '"Read Falcon/README.md"',
                     "Show me how a falcon flies", "Yes", "Read a poem"):
            self.assertIsNone(read_request(text))
