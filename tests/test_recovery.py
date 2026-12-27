import asyncio
import io
import json
import signal
import unittest
from contextlib import redirect_stdout
from unittest.mock import AsyncMock, Mock, patch

from wayne.brain import ModelError, Reply
from wayne.providers.codex_adapter import Server, rpc_error
from wayne.providers.codex_chat import dialogue_loop

OK = Reply("accepted", (2, 1), False)


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def simulate(self, inputs, replies, reconnect_errors=()):
        connection = Mock(server=True, model="fake")
        connection.ask = AsyncMock(side_effect=replies)
        errors = iter(reconnect_errors)

        async def connect():
            error = next(errors, None)
            if error:
                raise error
            connection.server = True

        async def close():
            connection.server = None

        connection.connect = AsyncMock(side_effect=connect)
        connection.close = AsyncMock(side_effect=close)
        output = io.StringIO()
        with patch("builtins.input", side_effect=[*inputs, "exit"]), redirect_stdout(output):
            self.assertEqual(await dialogue_loop(connection), "exit")
        return connection, output.getvalue()

    async def test_observer_skips_failure_retry_and_one_time_share(self):
        with patch("wayne.providers.codex_chat.approved_request",
                   return_value=[dict(role="user", content="shared")]):
            conn, out = await self.simulate(
                ["/routing observe on", "debug this", "/retry", "/share 1 question", "hi"],
                [ModelError("failed"), OK, OK, OK])
        self.assertEqual(conn.ask.await_count, 4)
        self.assertEqual(out.count("[Preview:"), 1)
        self.assertIn("[Preview: Ollama | Actual: Codex]", out)

    async def test_proposal_isolated_from_chat_and_retry(self):
        proposal = Reply('{"action":"read","target":"Falcon/README.md"}', (1, 1), False)
        command = "/propose Show me the overview document"
        conn, out = await self.simulate(
            ["earlier topic", command, "n", command, "y", "n", command, "y", "y",
             "/retry", "next"], [OK, proposal, proposal, OK])
        calls = [call.args[0] for call in conn.ask.await_args_list]
        self.assertEqual(len(calls), 4)
        self.assertEqual(out.count("# Falcon"), 1)
        self.assertNotIn("earlier topic", str(calls[1:3]))
        self.assertNotIn("# Falcon", str(calls))
        self.assertNotIn("overview document", str(calls[-1]))
        self.assertNotIn("Falcon", str(calls[-1]))
        self.assertIn("No ordinary request", out)

    async def test_codex_clarification_stays_local_until_separate_approval(self):
        clarify = Reply('{"action":"clarify"}', (1, 1), False)
        command = "/propose Show me the file with the addition logic."
        conn, out = await self.simulate(
            [command, "y", "the alu source", "n", command, "y", "the alu source code", "y",
             "new topic"], [clarify, clarify, OK])
        self.assertEqual(out.count("Proposed local read: Falcon/src/alu.py"), 2)
        self.assertEqual(out.count("def add8"), 1)
        self.assertEqual(conn.ask.await_count, 3)
        self.assertNotIn("the alu source", str(conn.ask.await_args_list))
        self.assertNotIn("def add8", str(conn.ask.await_args_list))
        self.assertEqual(conn.ask.await_args.args[0], [{"role": "user", "content": "new topic"}])

    async def test_choice_expires_on_topic_change_cancel_clear_or_interrupt(self):
        ask = "/propose Read the Falcon file."
        for event in ("/cancel", "/clear", KeyboardInterrupt(), "What is a resistor?"):
            with self.subTest(event=event):
                conn, out = await self.simulate([ask, event, "the alu source"], [OK, OK])
                self.assertNotIn("Proposed local read", out)
                self.assertEqual(conn.ask.await_args.args[0][-1]["content"], "the alu source")
                if event == "What is a resistor?":
                    self.assertEqual(conn.ask.await_count, 2)

    async def test_proposal_timeout_is_not_replayed(self):
        conn, out = await self.simulate(
            ["/propose show me the code", "y", "/retry", "/reconnect", "next"],
            [TimeoutError(), OK])
        self.assertEqual(conn.ask.await_count, 2)
        self.assertNotIn("show me the code", str(conn.ask.await_args))
        self.assertIn("Nothing was read", out)

    async def test_review_consent_and_isolation(self):
        command = "/review falcon"
        review = Reply('{"first_carry":255,"fix":"total > 255"}', (1, 1), False)
        conn, out = await self.simulate(
            ["private topic", command, "n", command, "y", "n",
             command, "y", "y", "/retry", "next"], [OK, review, OK])
        calls = [call.args[0] for call in conn.ask.await_args_list]
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(calls[1]), 1)
        self.assertNotIn("private topic", str(calls[1]))
        self.assertIn("total >= 255", str(calls[1]))
        self.assertNotIn("wayne-review-", str(calls[1]))
        self.assertNotIn("total", str(calls[2]))
        self.assertIn("Verified suggestion", out)

    async def test_failed_review_cannot_be_retried(self):
        conn, out = await self.simulate(
            ["/review falcon", "y", "y", "/retry", "/reconnect", "next"],
            [TimeoutError(), OK])
        self.assertEqual(conn.ask.await_count, 2)
        self.assertNotIn("add8", str(conn.ask.await_args))
        self.assertIn("No ordinary request", out)

    async def test_retry_only_when_requested(self):
        conn, out = await self.simulate(
            ["first", "second", "/history", "not sent", "/retry", "/retry", "third"],
            [OK, TimeoutError(), OK, OK], [ConnectionError()])
        calls = [call.args[0] for call in conn.ask.await_args_list]
        self.assertEqual(calls[1], calls[2])
        self.assertEqual(len(calls), 4)
        self.assertEqual([m["content"] for m in calls[-1]],
                         ["first", "accepted", "second", "accepted", "third"])
        self.assertIn("timed out", out)
        self.assertIn("Completed exchanges: 1", out)
        self.assertEqual(conn.connect.await_count, 2)

    async def test_reconnect_does_not_resend(self):
        conn, _ = await self.simulate(
            ["first", "failed", "/reconnect", "new question", "/retry"],
            [OK, ModelError("Disconnected"), OK])
        self.assertEqual(conn.ask.await_count, 3)
        self.assertNotIn("failed", str(conn.ask.await_args.args))
        self.assertIn("first", str(conn.ask.await_args.args))

    async def test_clear_discards_retry(self):
        conn, _ = await self.simulate(["first", "second", "/clear", "/retry", "/reconnect", "new"],
                                      [OK, ConnectionError(), OK])
        self.assertEqual(conn.ask.await_args.args[0], [{"role": "user", "content": "new"}])

    async def test_failed_share_is_not_retryable(self):
        with patch("wayne.providers.codex_chat.approved_request", return_value=[dict(role="user", content="private")]):
            conn, out = await self.simulate(["/share 1 test", "/retry", "/reconnect", "next"],
                                            [TimeoutError(), OK])
        self.assertEqual(conn.ask.await_count, 2)
        self.assertNotIn("private", str(conn.ask.await_args.args))
        self.assertIn("No ordinary request", out)

    async def test_held_question_survives_failed_share_without_replaying_it(self):
        private = [dict(role="user", content="one-time private fact")]
        with patch("config.CODEX_HISTORY_PAIRS", 1), \
                patch("wayne.providers.codex_chat.handoff.resume_note", return_value="old note"), \
                patch("wayne.providers.codex_chat.approved_request", return_value=private):
            conn, out = await self.simulate(
                ["/resume", "correction", "detour", "held question",
                 "/share 1 explain", "/retry", "/resend", "/reconnect",
                 "/resend", "y", "/resend", "/retry"],
                [OK, OK, TimeoutError(), OK])
        calls = [call.args[0] for call in conn.ask.await_args_list]
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[2], private)
        self.assertEqual([m["content"] for m in calls[3]],
                         ["detour", "accepted", "held question"])
        self.assertIn("Question still held", out)
        self.assertIn("No held question", out)

    async def test_ctrl_c_preserves_session_and_restores_handler(self):
        previous = signal.getsignal(signal.SIGINT)
        async def interrupted(request):
            signal.raise_signal(signal.SIGINT)
            await asyncio.sleep(1)
            self.fail("The pending request should have stopped")
        conn, out = await self.simulate(["question", "/history"], interrupted)
        self.assertIs(signal.getsignal(signal.SIGINT), previous)
        self.assertIn("Request interrupted", out)
        self.assertIn("Completed exchanges: 0", out)
        conn.close.assert_awaited_once()

    async def test_cancel_targets_pending_sample_only(self):
        process = Mock()
        started = asyncio.Event()
        async def read():
            if not started.is_set():
                started.set()
                await asyncio.Event().wait()
            return b'{"id":2,"result":{}}'
        process.stdout.readline = AsyncMock(side_effect=read)
        task = asyncio.create_task(Server(process).call("thread/sample", prompt="sample"))
        await started.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        sent = [json.loads(c.args[0]) for c in process.stdin.write.call_args_list]
        self.assertEqual(sent[1]["method"], "thread/sample/cancel")
        self.assertEqual(sent[1]["params"], {"requestId": sent[0]["id"]})

    def test_safe_error_categories(self):
        for kind, expected in [("usageLimitExceeded", "usage limit"), ("rateLimitExceeded", "rate limited"),
                               ("httpConnectionFailed", "network"), ("unauthorized", "sign-in"),
                               ("serverOverloaded", "busy"), ("unknown", "rejected")]:
            error = rpc_error("thread/sample", dict(data=dict(type=kind), message="private text"))
            self.assertIn(expected, str(error))
            self.assertNotIn("private text", str(error))
