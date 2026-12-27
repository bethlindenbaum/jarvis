import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from benchmarks.benchmark_cases import CASES, alu, grade
from benchmarks.compare_models import measure


class BenchmarkTests(unittest.TestCase):
    def test_all_byte_pairs_against_bit_logic(self):
        for a in range(256):
            for b in range(256):
                low = (a + b) & 255
                overflow = (~(a ^ b) & (a ^ low) & 128) >> 7
                self.assertEqual(alu(a, b), (low, (a + b) >> 8, overflow))

    def test_case_ids_and_isolated_prompts(self):
        self.assertEqual(len(set(c.name for c in CASES)), len(CASES))
        for case in CASES:
            first = case.messages("test")
            self.assertEqual(first[-1]["role"], "user")
            first[-1]["content"] = "changed"
            self.assertEqual(case.messages("test")[-1]["content"], case.prompt)

    def test_grade(self):
        expected = (128, 0, 1)
        self.assertEqual(grade("[128,0,1]", expected), "pass")
        self.assertEqual(grade("[128,1,0]", expected), "wrong")
        for answer in ("[128,false,true]", "[128,0]", "text", "[128,0,1] more"):
            self.assertEqual(grade(answer, expected), "format")
        self.assertEqual(grade("Hello", None), "review")

    def test_stream_metrics_and_cutoffs(self):
        client = Mock()
        final = SimpleNamespace(message=SimpleNamespace(content="0,1]"), done=True,
                                done_reason="stop", eval_count=10, eval_duration=500000000,
                                prompt_eval_count=50, load_duration=20)
        client.chat.return_value = [SimpleNamespace(message=SimpleNamespace(content=x))
                                    for x in ("", "[128,")] + [final]
        case = next(c for c in CASES if c.name == "alu-127-1")
        with patch("benchmarks.compare_models.monotonic", side_effect=[10, 11, 13]):
            row = measure(client, "test", case)
        self.assertEqual(row["status"], "pass")
        self.assertEqual((row["first_text_s"], row["elapsed_s"], row["tokens_per_second"]), (1, 3, 20))
        final.done_reason = "length"
        self.assertEqual(measure(client, "test", case)["status"], "truncated")
        final.done = False
        with self.assertRaises(ValueError):
            measure(client, "test", case)
        client.chat.return_value = []
        with self.assertRaises(ValueError):
            measure(client, "test", case)
