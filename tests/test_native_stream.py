import asyncio
import io
import signal
import unittest
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import AsyncMock, patch

from tests.test_native import Server
from wayne.brain import ModelError
from wayne.native.display import Display, respond
from wayne.native.session import Session
from wayne.providers.codex_adapter import Conversation, TurnTimeout


def event(method, **params):
    return dict(method=method, params={"threadId":"a", "turnId":"b", **params})


def start(phase="final_answer"):
    return event("item/started", item=dict(type="agentMessage", id="i", phase=phase))


def delta(text="abc", **opts):
    return event("item/agentMessage/delta", itemId="i", delta=text, **opts)


def end(text="abc", phase="final_answer"):
    return event("item/completed", item=dict(type="agentMessage", id="i", text=text, phase=phase))


def done(status="completed"):
    return event("turn/completed", turn=dict(id="b", status=status))


class Stream(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.server = AsyncMock()
        self.server.call.return_value = dict(turn=dict(id="b"))
        self.chat = Conversation(self.server, "a", "model")
        self.chunks = []

    async def play(self, events):
        self.server.receive.side_effect = events
        return (await self.chat.reply("hello", emit=self.chunks.append)).text

    async def test_multiple(self):
        result = await self.play([start(), delta("a"), delta("b"), end(), start(),
                                  delta("def"), end("def"), done()])
        self.assertEqual(result, "abc\ndef")
        self.assertEqual(self.chunks, ["a", "b", "c", "\ndef"])

    async def test_preserve_between_items(self):
        result = await self.play([start(), delta("first\n"), end("first\n"),
                                  start(), delta("    indented"), end("    indented"), done()])
        self.assertEqual(result, "first\n\n    indented")
        self.assertEqual(result, "".join(self.chunks))

    async def test_suppress_private(self):
        await self.play([start("commentary"), delta("secret"), end("secret", "commentary"),
                         event("item/reasoning/textDelta", delta="secret"),
                         start(), delta("secret", threadId="other"), delta("secret", turnId="wrong"),
                         end(), done()])
        self.assertEqual(self.chunks, ["abc"])

    async def test_no_start(self):
        await self.play([delta(), end(), done()])
        self.assertEqual(self.chunks, ["abc"])

    async def test_missing_final(self):
        with self.assertRaises(ModelError):
            await self.play([start(), delta(), done()])
        self.assertFalse(self.chat.ready)

    async def test_conflicting_final(self):
        with self.assertRaisesRegex(ModelError, "differed"):
            await self.play([start(), delta(), end("other"), done()])

    async def test_interrupted_not_complete(self):
        with self.assertRaises(ModelError):
            await self.play([start(), delta(), end(), done("interrupted")])

    async def test_resets_only_for_progress(self):
        events = iter([start(), delta("a"), delta("b"), delta("c"), end(), done()])
        async def receive():
            await asyncio.sleep(.02)
            return next(events)
        self.server.receive.side_effect = receive
        answer = await self.chat.reply("test", idle=.08, timeout=1)
        self.assertEqual(answer.text, "abc")
        self.assertGreater(self.chat.elapsed_s, .08)

    async def timeout_case(self, item, idle, total, phrase):
        events = iter([start()])
        async def receive():
            await asyncio.sleep(.004)
            return next(events, item)
        self.server.receive.side_effect = receive
        self.server.interrupt.return_value = "interrupted"
        with self.assertRaisesRegex(TurnTimeout, phrase):
            await self.chat.reply("test", idle=idle, timeout=total)
        self.server.interrupt.assert_awaited_once_with("a", "b")

    async def test_wrong_turn_idle(self):
        await self.timeout_case(delta(turnId="other"), .04, .5, "no response progress")

    async def test_keepalive_idle(self):
        await self.timeout_case(event("account/rateLimits/updated"), .04, .5, "no response progress")

    async def test_total_limit(self):
        await self.timeout_case(delta(), .04, .09, "total response limit")

    async def test_indicator(self):
        out = io.StringIO()
        with redirect_stdout(out), patch.object(out, "isatty", return_value=True):
            display = Display()
            task = asyncio.create_task(display.waiting())
            await asyncio.sleep(.01)
            display.emit("a\x1bb")
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.assertIn("Thinking", out.getvalue())
        self.assertIn("Wayne: a b", out.getvalue())

    async def test_signal(self):
        handler = signal.getsignal(signal.SIGINT)
        session = AsyncMock()
        session.chat = self.chat
        self.chat.active = "b"
        async def send(prompt):
            session.emit("unfinished")
            signal.raise_signal(signal.SIGINT)
            await asyncio.sleep(.2)
        session.send.side_effect = send
        session.cancelled.return_value = True
        with redirect_stdout(io.StringIO()) as out:
            timing = await respond(session, "hello")
        self.assertIs(signal.getsignal(signal.SIGINT), handler)
        self.assertIn("incomplete", out.getvalue())
        self.assertIn("Stopped", timing)
        session.send.assert_awaited_once()

    async def test_long_sequence(self):
        for _ in range(100):
            self.chunks.clear()
            text = "µ"*15000
            self.assertEqual(await self.play([start(), delta(text), end(text), done()]), text)
            self.assertEqual(self.chunks, [text])


class Recovery(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        server = Server()
        self.session = Session(server, folder.name, Path(folder.name)/"index")
        self.session.saved["abc"] = "t1"
        self.rows = [dict(id="t2", status="interrupted", items=[dict(type="userMessage")]), server.turn]
        async def recent(server, tid, limit):
            return self.rows[:limit]
        active = patch("wayne.native.session.recent", recent)
        active.start()
        self.addCleanup(active.stop)

    async def test_known(self):
        await self.session.recover("abc", "t2")
        self.assertEqual(self.session.saved["abc"], "t2")

    async def test_wrong_base(self):
        self.session.saved["abc"] = "wrong"
        with self.assertRaises(ModelError):
            await self.session.recover("abc", "t2")

    async def test_wrong_target(self):
        with self.assertRaises(ModelError):
            await self.session.recover("abc", "other")

    async def test_foreign(self):
        with self.assertRaises(ModelError):
            await self.session.recover("foreign", "t2")

    async def test_reject_action(self):
        self.rows[0]["items"].append(dict(type="fileChange"))
        with self.assertRaises(ModelError):
            await self.session.recover("abc", "t2")

    async def test_reject_completed(self):
        self.rows[0]["status"] = "completed"
        with self.assertRaises(ModelError):
            await self.session.recover("abc", "t2")


class EdgeCases(unittest.IsolatedAsyncioTestCase):
    async def test_unconfirmed_interrupt(self):
        session = AsyncMock()
        session.send.side_effect = TurnTimeout("timed out")
        session.cancelled.return_value = False
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ModelError, "unconfirmed"):
            await respond(session, "one request")
        session.send.assert_awaited_once()

    async def test_saved_timeout(self):
        session = AsyncMock()
        session.send.side_effect = TurnTimeout("timed out")
        session.cancelled.return_value = True
        with redirect_stdout(io.StringIO()):
            timing = await respond(session, "one request")
        self.assertIn("timed out", timing)
        session.send.assert_awaited_once()

    async def test_timing_is_local(self):
        from wayne.native.terminal import terminal
        session = AsyncMock()
        session.load = lambda: None
        session.chat = None
        session.send.return_value = "test"
        with redirect_stdout(io.StringIO()) as out, patch("builtins.input",
                side_effect=["new", "yes", "hi", "/timing", "exit"]):
            await terminal(session)
        self.assertIn("First text", out.getvalue())
        session.send.assert_awaited_once_with("hi")

    async def test_many_deltas(self):
        server = AsyncMock()
        server.call.return_value = dict(turn=dict(id="b"))
        chat = Conversation(server, "a", "model")
        chunks = []
        server.receive.side_effect = [start()] + [delta("µ")]*3000 + [end("µ"*3000), done()]
        answer = await chat.reply("test", emit=chunks.append)
        self.assertEqual(len(chunks), 3000)
        self.assertEqual("".join(chunks), answer.text)
