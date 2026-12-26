import io
import json
import runpy
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import codex_chat as chat
from brain import ModelError, Reply


def source():
    return dict(id="starter", environments=[], turns=[dict(
        id="seed", status="completed", items=[
            dict(type="userMessage", content=[dict(text=chat.CHECK)]),
            dict(type="agentMessage", text="READY")])])


class SwitchingTests(unittest.TestCase):
    def run_chat(self, lines):
        out = io.StringIO()
        with patch("builtins.input", side_effect=lines), redirect_stdout(out), \
                patch("session_summary.save_session"), patch("saved_context.retrieve", return_value=(None, "")), \
                patch("brain.generate", return_value=Reply("local answer", (5, 2), False)), \
                patch.object(chat, "STARTER") as starter, patch.object(chat, "open_server") as start:
            starter.read_text.return_value = "starter"
            server = start.return_value.__aenter__.return_value
            async def call(method, **args):
                if method == "thread/resume":
                    return dict(thread=dict(id="starter"), sandbox=dict(type="readOnly", networkAccess=False),
                                modelProvider="openai", approvalPolicy="never", model="fake")
                if method == "thread/settings/update":
                    self.assertEqual(args["environments"], [])
                    return {}
                if method == "thread/read":
                    return dict(thread=source())
                self.assertEqual(method, "thread/sample")
                return dict(text="cloud answer", sourceTurnId="seed")
            server.call = AsyncMock(side_effect=call)
            state = runpy.run_path(str(Path(__file__).with_name("main.py")))
        return state, out.getvalue(), server.call.call_args_list

    def test_switch_clear_and_return(self):
        state, out, calls = self.run_chat([
            "private local text", "/provider codex", "yes", "/provider", "/memories",
            "first", "second", "/clear", "third", "/provider ollama", "/provider", "exit"])
        prompts = [json.loads(c.kwargs["prompt"].split("\n", 1)[1]) for c in calls if c.args[0] == "thread/sample"]
        self.assertEqual([[m["content"] for m in p] for p in prompts],
                         [["first"], ["first", "cloud answer", "second"], ["third"]])
        self.assertNotIn("private local text", str(calls))
        self.assertEqual(len(state["messages"]), 1)
        self.assertIsNone(state["last_context"])
        self.assertIn("Back on Ollama", out)

    def test_decline_keeps_local_chat(self):
        state, _, calls = self.run_chat(["private", "/provider codex", "no", "exit"])
        self.assertEqual(state["messages"][1]["content"], "private")
        self.assertFalse(calls)


class IsolationTests(unittest.IsolatedAsyncioTestCase):
    async def test_unsafe_thread_blocks_prompt(self):
        for change in (dict(environments=[{"environmentId":"local"}]), dict(environments=None),
                       dict(turns=[]), dict(id="wrong")):
            server = Mock()
            server.call = AsyncMock(return_value=dict(thread=source() | change))
            with self.assertRaises(ModelError):
                await chat.sample(server, "starter", "seed", [{"content":"sensitive"}])
            server.call.assert_awaited_once_with("thread/read", threadId="starter", includeTurns=True)

    async def test_no_retry_on_tool_attempt_or_changed_source(self):
        for text, turn in [(None, "seed"), ("text", "different")]:
            server = Mock()
            server.call = AsyncMock(side_effect=[dict(thread=source()),
                dict(text=text, sourceTurnId=turn), dict(thread=source())])
            with self.assertRaises(ModelError):
                await chat.sample(server, "starter", "seed", [])
            methods = [c.args[0] for c in server.call.call_args_list]
            self.assertEqual(methods.count("thread/sample"), 1)
            self.assertNotIn("turn/start", methods)
