from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

from benchmarks import evaluate_trial as benchmark
from wayne.brain import Reply
from wayne.routing.registry import Status


class TrialBenchmarkTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(benchmark.trial.codex_chat, "STARTER"))
        conn = self.enterContext(patch.object(benchmark.trial.codex_chat, "Connection",
                                              autospec=True)).return_value
        conn.server = Mock(call=AsyncMock(return_value={"ordinaryUsageAllowed": True}))
        conn.model = "synthetic"
        self.conn = conn
        self.enterContext(patch("wayne.routing.registry._local_status", return_value=Status.INSTALLED))
        self.enterContext(patch.object(benchmark.brain.OllamaProvider, "generate",
                                       return_value=Reply("local", (1, 1), False)))
        self.sample = self.enterContext(patch.object(benchmark.trial.codex_chat, "interruptible",
                                                     return_value=Reply("cloud", (1, 1), False)))

    async def test_benchmark_replays_complete_scenarios(self):
        file = StringIO()
        await benchmark.run(file)
        rows = [json.loads(line) for line in file.getvalue().splitlines()]
        self.assertEqual(len(rows), 51)
        self.assertEqual(sum(row["index"] == 1 for row in rows), 11)
        self.assertEqual(self.sample.await_count, sum(r["provider"] == "codex" for r in rows))
        with self.assertRaises(ValueError):
            benchmark.summarize(rows[:-1])
        rows[0]["pairs"] = 1
        with self.assertRaises(ValueError):
            benchmark.summarize(rows)

    async def test_refuses_additional_consent(self):
        self.conn.server.call.return_value = {"ordinaryUsageAllowed": False}
        with self.assertRaisesRegex(RuntimeError, "additional confirmation"):
            await benchmark.run(StringIO())
        self.sample.assert_not_called()
        self.conn.close.assert_awaited_once()
