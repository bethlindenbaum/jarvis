import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from benchmarks.agent_study import checked
from benchmarks.agent_tools import StudyServer, apply_fixture, failures
from benchmarks.history_excerpt import excerpt
from benchmarks.study_mcp import BUG, FIX, respond


class StudyTests(unittest.TestCase):
    def test_session_boundary(self):
        row = dict(thread=dict(id="branch", cwd="/", ephemeral=False), model="test",
                   sandbox=dict(type="readOnly", networkAccess=False),
                   approvalPolicy="never", modelProvider="openai")
        self.assertEqual(checked(None, row, "/", False, exclude="source").thread, "branch")
        for change in (dict(approvalPolicy="on-request"), dict(modelProvider="other"),
                       dict(sandbox=dict(type="readOnly", networkAccess=True)),
                       dict(sandbox=dict(type="workspaceWrite", networkAccess=False)),
                       *[dict(thread={**row["thread"], **patch}) for patch in
                         (dict(id="source"), dict(ephemeral=True), dict(cwd="/tmp"))]):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                checked(None, {**row, **change}, "/", False, exclude="source")
        with self.assertRaises(RuntimeError):
            checked(None, row, "/", False, expected="source")

    def test_exact_edit_only(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "adder.py"
            path.write_text(BUG)
            for answer in (False, "y", 1, None):
                apply_fixture(path, "a+b > 255", answer)
                self.assertEqual(path.read_text(), BUG)
            with self.assertRaises(RuntimeError):
                apply_fixture(path, "arbitrary code", True)
            self.assertEqual(failures(BUG), 256)
            apply_fixture(path, "a+b > 255", True)
            self.assertEqual(failures(path.read_text()), 0)
            with self.assertRaises(RuntimeError):
                apply_fixture(path, "a+b > 255", True)
            with self.assertRaises(RuntimeError):
                failures("raise Exception()")

    def test_mcp_scope(self):
        for name, args in (("delete", {}), ("inspect_adder", {"path": "../secret"}),
                           ("preview_layout", {"execute": True})):
            with self.assertRaises(ValueError):
                respond("tools/call", dict(name=name, arguments=args))
        preview = respond("tools/call", dict(name="preview_layout"))
        self.assertIn("No windows moved", preview["content"][0]["text"])

    def test_unexpected_events(self):
        async def reject(event):
            stream = asyncio.StreamReader()
            stream.feed_data(json.dumps(event).encode() + b"\n")
            with self.assertRaises(RuntimeError):
                await StudyServer(SimpleNamespace(stdout=stream)).receive()
        asyncio.run(reject(dict(method="approval", id=1)))
        for item in (dict(type="fileChange"), dict(type="commandExecution"),
                     dict(type="mcpToolCall", server="other")):
            asyncio.run(reject(dict(method="item/started", params=dict(item=item))))


class HistoryTests(unittest.TestCase):
    def setUp(self):
        def node(parent, role, value):
            return dict(parent=parent, message=dict(author=dict(role=role),
                        content=dict(content_type="text", parts=[value])))
        self.record = dict(current_node="b", mapping={
            "root": node(None, "system", "hidden"),
            "a": node("root", "user", "test question"),
            "b": node("a", "assistant", "test answer"),
            "c": node("a", "assistant", "discarded")})

    def test_selected_text_only(self):
        self.assertEqual(excerpt(self.record, "b", {"a", "b"}),
                         [("user", "test question"), ("assistant", "test answer")])
        self.assertEqual(excerpt(self.record, "b", {"a"}), [("user", "test question")])

    def test_wrong_branch_or_invalid(self):
        for selection in (set(), {"root"}, {"c"}, {"missing"}):
            with self.assertRaises(ValueError):
                excerpt(self.record, "b", selection)
        with self.assertRaises(ValueError):
            excerpt(self.record, "b", {"a"}, budget=1)
        self.record["mapping"]["root"]["parent"] = "b"
        with self.assertRaises(ValueError):
            excerpt(self.record, "b", {"a"})

    def test_hidden_and_tool_messages(self):
        for patch in (dict(recipient="tool"), dict(content=dict(content_type="image")),
                      dict(metadata={"is_visually_hidden_from_conversation": True})):
            self.record["mapping"]["b"]["message"].update(patch)
            with self.assertRaises(ValueError):
                excerpt(self.record, "b", {"b"})
            self.setUp()
