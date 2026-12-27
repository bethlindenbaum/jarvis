import json
import unittest
from unittest.mock import AsyncMock, Mock

from benchmarks.benchmark_cases import CASES
from wayne.brain import ModelError
from wayne.providers.codex_adapter import Server, check_thread


def thread():
    return dict(thread=dict(id="t", ephemeral=True, cwd="/tmp"),
                sandbox=dict(type="readOnly", networkAccess=False),
                approvalPolicy="never", modelProvider="openai", model="test")


class PrototypeTests(unittest.IsolatedAsyncioTestCase):
    def test_settings(self):
        check_thread(thread(), "/tmp")
        for change in [dict(sandbox=dict(type="workspaceWrite")),
                       dict(sandbox=dict(type="readOnly", networkAccess=True)),
                       dict(approvalPolicy="on-request"), dict(modelProvider="other"),
                       dict(thread=dict(ephemeral=False, cwd="/tmp"))]:
            with self.assertRaises(ModelError):
                check_thread(thread() | change, "/tmp")

    async def test_rejects_requests_and_tools(self):
        process = Mock()
        for event in [dict(id=1, method="item/commandExecution/requestApproval"),
                      dict(method="item/started", params=dict(item=dict(type="fileChange")))]:
            process.stdout.readline = AsyncMock(return_value=json.dumps(event))
            with self.assertRaises(ModelError):
                await Server(process).receive()
            process.stdin.write.assert_not_called()

    async def test_turn_matching(self):
        server = Server(Mock())
        server.call = AsyncMock(side_effect=[thread(), dict(turn=dict(id="new"))])
        def message(turn, text):
            return dict(method="item/completed", params=dict(threadId="t", turnId=turn,
                        item=dict(type="agentMessage", text=text)))
        server.receive = AsyncMock(side_effect=[
            message("old", "unrelated"), message("new", "Hello"),
            dict(method="turn/completed", params=dict(threadId="t",
                 turn=dict(id="new", status="completed")))])
        chat = await server.start_thread("/tmp", "test")
        row = await chat.reply(CASES[0].prompt)
        self.assertEqual(row.text, "Hello")

    async def test_partial_answer_is_not_success(self):
        server = Server(Mock())
        server.call = AsyncMock(side_effect=[thread(), dict(turn=dict(id="new"))])
        server.receive = AsyncMock(return_value=dict(method="turn/completed",
            params=dict(threadId="t", turn=dict(id="new", status="interrupted"))))
        with self.assertRaises(ModelError):
            await (await server.start_thread("/tmp", "test")).reply(CASES[0].prompt)

    async def test_timeout_interrupts_and_disables_thread(self):
        import asyncio
        from wayne.providers.codex_adapter import Conversation
        server = AsyncMock()
        server.call.return_value = {"turn": {"id": "active"}}
        server.receive.side_effect = asyncio.Event().wait
        server.interrupt.return_value = "interrupted"
        chat = Conversation(server, "thread", "test")
        with self.assertRaisesRegex(ModelError, "timed out"):
            await chat.reply("test", timeout=0.02)
        server.interrupt.assert_awaited_once_with("thread", "active")
        with self.assertRaisesRegex(ModelError, "closed"):
            await chat.reply("retry")
        server.call.assert_awaited_once()

    async def test_rejects_api_key_and_closes_process(self):
        from unittest.mock import patch
        from wayne.providers.codex_adapter import open_server
        process = Mock(returncode=None)
        process.wait = AsyncMock()
        process.stdout.readline = AsyncMock(side_effect=[
            b'{"id":1,"result":{}}', b'{"id":2,"result":{"account":{"type":"apiKey"}}}'])
        with patch("wayne.providers.codex_adapter.codex_executable", return_value="/mock/codex"), \
                patch("asyncio.create_subprocess_exec", return_value=process):
            with self.assertRaisesRegex(ModelError, "ChatGPT"):
                async with open_server("/tmp"):
                    self.fail("Server accepted unexpected authentication")
        process.terminate.assert_called_once()
        process.wait.assert_awaited_once()

    async def test_disconnection_and_tool_events_close_chat(self):
        from wayne.providers.codex_adapter import Conversation
        for event in (b'', b'invalid', b'{"method":"item/started","params":{"item":{"type":"commandExecution"}}}'):
            process = Mock()
            process.stdout.readline = AsyncMock(side_effect=[
                b'{"id":1,"result":{"turn":{"id":"x"}}}', event])
            chat = Conversation(Server(process), "t", "test")
            with self.assertRaises(ModelError):
                await chat.reply("hello")
            self.assertFalse(chat.ready)
            process.stdin.write.assert_called_once()

    async def test_followup_preserves_thread_and_user_role(self):
        from wayne.providers.codex_adapter import Conversation
        server = AsyncMock()
        server.call.side_effect = [{"turn": {"id": str(i)}} for i in range(2)]
        events = []
        for turn in ("0", "1"):
            for phase in ("commentary", "final_answer"):
                events.append(dict(method="item/completed", params=dict(threadId="t", turnId=turn,
                    item=dict(type="agentMessage", phase=phase, text=phase))))
            events.append(dict(method="turn/completed", params=dict(threadId="t",
                          turn=dict(id=turn, status="completed"))))
        server.receive.side_effect = events
        chat = Conversation(server, "t", "test")
        for prompt in ("first", "second"):
            result = await chat.reply(prompt)
            self.assertEqual(result.text, "final_answer")
            server.call.assert_awaited_with("turn/start", threadId="t",
                                           input=[dict(type="text", text=prompt)])

    def test_cli_discovery_without_desktop_path(self):
        from unittest.mock import patch
        from wayne.providers.codex_adapter import BUNDLED_CLI, codex_executable
        with patch("shutil.which", side_effect=lambda path: path if path == str(BUNDLED_CLI) else None):
            self.assertEqual(codex_executable(), str(BUNDLED_CLI))
        with patch("shutil.which", side_effect=[None, "/opt/bin/codex"]):
            self.assertEqual(codex_executable(), "/opt/bin/codex")
        with patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(ModelError, "CLI not found"):
                codex_executable()
