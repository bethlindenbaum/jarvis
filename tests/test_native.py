import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from wayne.brain import ModelError
from wayne.memory import database
from wayne.native.history import catalog, preview
from wayne.native.session import Session, allowance
from wayne.native.terminal import share, terminal
from wayne.routing.modes import startup


class Server:
    def __init__(self):
        self.methods = []
        self.row = dict(id="abc", updatedAt=1, cwd="/demo", name="Demo",
                        status={"type": "notLoaded"}, environments=[])
        self.turn = dict(id="t1", status="completed", items=[
            dict(type="userMessage", content=[dict(type="text", text="hello"),
                                              dict(type="image", url="private")]),
            dict(type="reasoning", text="private"),
            dict(type="agentMessage", phase="commentary", text="private"),
            dict(type="commandExecution", text="private"),
            dict(type="agentMessage", text="answer")])
        self.result = dict(thread=dict(self.row, ephemeral=False), model="test",
                           sandbox=dict(type="readOnly", networkAccess=False),
                           approvalPolicy="never", modelProvider="openai")
        self.usage = dict(ordinaryUsageAllowed=True, rateLimits=dict(primary=dict(usedPercent=30)))

    async def call(self, method, **params):
        self.methods.append((method, params))
        if method == "thread/list":
            return dict(data=[self.row])
        if method == "thread/read":
            return dict(thread=self.row)
        if method == "thread/turns/list":
            return dict(data=[self.turn])
        if method == "account/rateLimits/read":
            return self.usage
        if method in ("thread/start", "thread/resume", "thread/fork"):
            return self.result
        if method != "thread/settings/update":
            raise AssertionError(method)


class NativeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name)/"native.json"
        self.server = Server()
        self.session = Session(self.server, "/demo", self.file)

    def test_mode(self):
        self.assertEqual(startup(["--mode", "native"], interactive=False), "native")
        self.assertEqual(startup([], interactive=False), "local")

    async def test_catalog(self):
        self.server.row.update(name="a\n\x1b[31m", preview="private")
        rows, _ = await catalog(self.server, "cursor")
        self.assertNotIn("private", rows["abc"])
        self.assertNotIn("\x1b", rows["abc"])
        self.assertNotIn("\n", rows["abc"])
        params = self.server.methods[0][1]
        self.assertTrue(params["currentAccountOnly"] and params["useStateDbOnly"])
        self.assertEqual(params["cursor"], "cursor")

    async def test_preview(self):
        data = await preview(self.server, "abc")
        self.assertEqual(data.messages, (("user", "hello"), ("assistant", "answer")))
        self.assertFalse(self.server.methods[1][1]["includeTurns"])
        self.assertNotIn("private", data.payload())

    async def test_busy(self):
        self.server.turn["status"] = "inProgress"
        data = await preview(self.server, "abc")
        self.assertTrue(data.busy)
        self.assertFalse(data.messages)

    async def test_wrong_thread(self):
        with self.assertRaises(ModelError):
            await preview(self.server, "unexpected")
        self.assertEqual(len(self.server.methods), 1)

    async def test_starter(self):
        self.file.write_text("abc")
        with patch("wayne.native.history.STARTER", self.file):
            self.assertFalse((await catalog(self.server))[0])
            with self.assertRaises(ModelError):
                await preview(self.server, "abc")

    async def test_abandoned_preview(self):
        with patch("builtins.input", side_effect=["browse", "1", "", ""]):
            await terminal(self.session)
        self.assertEqual({m for m, _ in self.server.methods},
                         {"thread/list", "thread/read", "thread/turns/list"})

    async def test_denied(self):
        for inputs in (["new", "n"], ["browse", "1", "copy", ""], ["new", "y", "exit"]):
            with patch("builtins.input", side_effect=inputs):
                await terminal(self.session)
        self.assertTrue(all(m in {"thread/list", "thread/read", "thread/turns/list"}
                            for m, _ in self.server.methods))

    async def test_copy(self):
        session = self.session
        session.open = AsyncMock()
        session.send = AsyncMock(return_value="ok")
        with patch("builtins.input", side_effect=["browse", "1", "copy", "y", "/unknown",
                                                  "question", "next", "exit"]):
            await terminal(session)
        prompts = [c.args[0] for c in session.send.await_args_list]
        self.assertEqual(len(prompts), 2)
        self.assertIn("hello", prompts[0])
        self.assertNotIn("private", prompts[0])
        self.assertEqual(prompts[1], "next")

    async def test_no_unowned_resume(self):
        for mode in ("resume", "fork"):
            with self.assertRaises(ModelError):
                await self.session.open(mode, "abc")
        self.assertFalse(self.server.methods)

    async def test_stale_or_busy(self):
        self.session.saved["abc"] = "changed"
        with self.assertRaises(ModelError):
            await self.session.open("resume", "abc")
        self.session.saved["abc"] = "t1"
        self.server.row["status"]["type"] = "active"
        with self.assertRaises(ModelError):
            await self.session.open("fork", "abc")
        self.assertFalse(any(m in ("thread/resume", "thread/fork") for m, _ in self.server.methods))

    async def test_wrong_fork(self):
        self.session.saved["abc"] = "t1"
        with self.assertRaises(ModelError):
            await self.session.open("fork", "abc")
        self.assertIsNone(self.session.chat)

    async def test_unsafe_session(self):
        self.server.result["sandbox"]["networkAccess"] = True
        with self.assertRaises(ModelError):
            await self.session.open()
        self.assertIsNone(self.session.chat)

    async def test_allowance(self):
        await allowance(self.server)
        for usage in ({}, dict(ordinaryUsageAllowed=False),
                      dict(ordinaryUsageAllowed=True, rateLimits=dict(primary=dict(usedPercent=90)))):
            self.server.usage = usage
            with self.assertRaises(ModelError):
                await allowance(self.server)

    async def test_environment(self):
        await self.session.open()
        self.server.row.update(status={"type":"idle"}, environments=[{}])
        with self.assertRaises(ModelError):
            await self.session.send("do not send")

    async def test_mismatched_completion(self):
        await self.session.open()
        self.server.row["status"]["type"] = "idle"
        self.session.chat.reply = AsyncMock()
        self.session.chat.completed_turn = "other"
        with self.assertRaises(ModelError):
            await self.session.send("test")
        self.assertFalse(self.file.exists())

    def test_registry(self):
        self.session.record("abc", "t1")
        self.assertEqual(json.loads(self.file.read_text()), {"abc":"t1"})
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.file.write_text('{"abc": 3}')
        with self.assertRaises(ModelError):
            self.session.load()

    def test_memory(self):
        with patch.object(database, "DATABASE_PATH", self.file):
            with closing(database.connect_database()) as db:
                database.create_memories_table(db)
                database.save_memory(db, "test", "one", "lemon")
                database.save_memory(db, "test", "two", "secret")
            with patch("builtins.input", side_effect=["n", "yes"]):
                self.assertIsNone(share("/share 1 tell me"))
                result = share("/share 1 tell me")
                self.assertIn("lemon", result)
                self.assertNotIn("secret", result)
                self.assertIsNone(share("/share 3 tell me"))

    async def test_preview_bound_and_escapes(self):
        self.server.turn["items"][0]["content"][0]["text"] = "\x1b" + "x"*1300
        data = await preview(self.server, "abc")
        self.assertEqual(len(data.messages[0][1]), 1201)
        self.assertNotIn("\x1b", data.messages[0][1])

    async def test_external_cannot_request_resume(self):
        with patch("builtins.input", side_effect=["browse", "1", "resume", ""]):
            await terminal(self.session)
        self.assertNotIn("thread/resume", [m for m, _ in self.server.methods])

    async def test_newer_turn_after_open(self):
        self.session.saved["abc"] = "t1"
        await self.session.open("resume", "abc")
        self.server.turn["id"] = "t2"
        with self.assertRaises(ModelError):
            await self.session.send("do not send")
        self.assertNotIn("turn/start", [m for m, _ in self.server.methods])

    async def test_failed_quota_read(self):
        server = AsyncMock()
        server.call.side_effect = ModelError("offline")
        with self.assertRaises(ModelError):
            await allowance(server)
        server.call.assert_awaited_once_with("account/rateLimits/read")
