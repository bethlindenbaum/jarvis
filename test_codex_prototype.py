import json
import unittest
from unittest.mock import AsyncMock, Mock

from benchmark_cases import CASES
from codex_prototype import Server, check_thread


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
            with self.assertRaises(RuntimeError):
                check_thread(thread() | change, "/tmp")

    async def test_rejects_requests_and_tools(self):
        process = Mock()
        for event in [dict(id=1, method="item/commandExecution/requestApproval"),
                      dict(method="item/started", params=dict(item=dict(type="fileChange")))]:
            process.stdout.readline = AsyncMock(return_value=json.dumps(event))
            with self.assertRaises(RuntimeError):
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
        row = await server.run_case("/tmp", CASES[0])
        self.assertEqual(row["answer"], "Hello")

    async def test_partial_answer_is_not_success(self):
        server = Server(Mock())
        server.call = AsyncMock(side_effect=[thread(), dict(turn=dict(id="new"))])
        server.receive = AsyncMock(return_value=dict(method="turn/completed",
            params=dict(threadId="t", turn=dict(id="new", status="interrupted"))))
        with self.assertRaises(RuntimeError):
            await server.run_case("/tmp", CASES[0])
