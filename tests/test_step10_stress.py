"""Deterministic stress and fault tests. No network or personal database."""
from contextlib import closing, redirect_stdout
import io
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

from wayne.providers import codex_chat as chat
import config
from wayne.memory import database
from wayne.memory import handoff
from wayne.memory import local_recall
from wayne.brain import ModelError, Reply
from tests.test_provider_switch import source


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(database, "DATABASE_PATH", Path(folder) / "test.db"))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def test_handoff_before_first_preference(self):
        with patch("builtins.input", return_value="yes"):
            handoff.save_note("/handoff Start with the ALU.", [])
            local_recall.handle_local("My favorite animal is an otter")
        self.assertEqual(local_recall.lookup(memory_id=1)[2], "an otter")

    def test_legacy_handoff_only_database(self):
        with closing(database.connect_database()) as db, db:
            db.execute("CREATE TABLE handoff(id INTEGER PRIMARY KEY, note TEXT NOT NULL)")
            db.execute("INSERT INTO handoff VALUES(1, 'original')")
        database.inspect_memories()
        self.assertIn("No memories saved yet", self.output.getvalue())
        with patch("builtins.input", return_value="yes"):
            local_recall.handle_local("My favorite color is teal")
            self.assertEqual(handoff.resume_note(cloud=False), "original")
        self.assertEqual(local_recall.lookup(memory_id=1)[2], "teal")

    def test_cancel_approval_keeps_chat(self):
        for exception in (KeyboardInterrupt, EOFError):
            with patch("builtins.input", side_effect=exception):
                self.assertFalse(local_recall.confirm("Send?"))

    def test_broken_database_does_not_forward_or_replace(self):
        path = database.DATABASE_PATH
        path.write_bytes(b"invalid database")
        self.assertTrue(local_recall.handle_local("What is my favorite animal?"))
        self.assertIsNone(local_recall.approved_request("/share 1 explain"))
        self.assertIsNone(handoff.resume_note(cloud=True))
        self.assertEqual(path.read_bytes(), b"invalid database")

    def test_value_deleted_before_update_cannot_be_recreated_without_consent(self):
        with closing(database.connect_database()) as db:
            database.create_memories_table(db)
            database.save_memory(db, "preference", "favorite_color", "red")
            lookup = local_recall.lookup
            def concurrent_delete(**kwargs):
                snapshot = lookup(**kwargs)
                database.delete_memory(db, "preference", "favorite_color", "red")
                return snapshot
            with patch.object(local_recall, "lookup", side_effect=concurrent_delete), \
                    patch("builtins.input", return_value="no"):
                local_recall.handle_local("My favorite color is blue")
            self.assertEqual(database.list_memories(db), [])

    def test_confirmed_update_never_recreates_deleted_value(self):
        with closing(database.connect_database()) as db:
            database.create_memories_table(db)
            database.save_memory(db, "preference", "favorite_color", "red")
            def delete_then_approve(_):
                database.delete_memory(db, "preference", "favorite_color", "red")
                return "yes"
            with patch("builtins.input", side_effect=delete_then_approve):
                local_recall.handle_local("My favorite color is blue")
            self.assertEqual(database.list_memories(db), [])
            self.assertIn("changed elsewhere", self.output.getvalue())

    def test_share_uses_preview_when_value_changes_during_confirmation(self):
        with closing(database.connect_database()) as db:
            database.create_memories_table(db)
            database.save_memory(db, "preference", "favorite_color", "indigo")
            def approve(_):
                database.update_memory(db, "preference", "favorite_color", "secret replacement")
                return "yes"
            with patch("builtins.input", side_effect=approve):
                request = local_recall.approved_request("/share 1 suggest colors")
            self.assertIn("indigo", str(request))
            self.assertNotIn("secret replacement", str(request))

    def test_1000_randomized_windows_against_independent_reference(self):
        rng = random.Random(1018)
        def size(items):
            return len(json.dumps(items, ensure_ascii=False).encode())
        for _ in range(1000):
            limit = rng.randint(80, 4000)
            count = rng.randint(0, 25)
            pairs = [[dict(role=role, content=f'{i}🐢"\\\n' * rng.randint(1, 24))
                      for role in ("user", "assistant")] for i in range(count)]
            note = rng.choice([None, "carry flag"])
            prefix = [dict(role="user", content=handoff.background(note))] if note else []
            text = "ñ" * rng.randint(1, 180)
            history = [item for pair in pairs for item in pair]
            expected = prefix + history[-2 * config.CODEX_HISTORY_PAIRS:] + [dict(role="user", content=text)]
            while size(expected) > limit and len(expected) > len(prefix) + 1:
                del expected[len(prefix):len(prefix) + 2]
            with patch.object(config, "CODEX_DIALOGUE_BYTES", limit):
                actual = chat.bounded_request(history, text, note)
            self.assertEqual(actual, expected if size(expected) <= limit else None)


class StressTests(unittest.IsolatedAsyncioTestCase):
    async def test_300_turns_with_repeated_faults_and_clears(self):
        conn = Mock(server=True, model="synthetic")
        turns = []
        disconnects = 0
        async def ask(request):
            nonlocal disconnects
            number = int(request[-1]["content"].split()[-1])
            self.assertEqual(request[:-1], turns[-2 * config.CODEX_HISTORY_PAIRS:])
            if number % 17 == 0:
                disconnects += 1
                raise ConnectionError()
            answer = f"reply {number}"
            turns.extend([request[-1], dict(role="assistant", content=answer)])
            return Reply(answer, (10, 3), False)
        async def close():
            conn.server = None
        async def connect():
            conn.server = True
        conn.ask, conn.close, conn.connect = ask, close, connect
        def inputs():
            for index in range(300):
                if index % 49 == 0:
                    turns.clear()
                    yield "/clear"
                yield f"question {index}"
                if index % 17 == 0:
                    yield "/reconnect"
            yield "exit"
        with patch("builtins.input", side_effect=inputs()), redirect_stdout(io.StringIO()):
            await chat.dialogue_loop(conn)
        self.assertEqual(disconnects, 18)
        self.assertEqual(turns[-1]["content"], "reply 299")

    async def test_changed_permissions_after_sample_reject_reply(self):
        server = Mock()
        unsafe = source() | dict(environments=[{"environmentId":"local"}])
        server.call = AsyncMock(side_effect=[dict(thread=source()),
            dict(text="untrusted", sourceTurnId="seed"), dict(thread=unsafe)])
        with self.assertRaises(ModelError):
            await chat.sample(server, "starter", "seed", [])
        self.assertEqual(server.call.await_count, 3)

    async def test_missing_or_empty_turn_id_blocks_send(self):
        for invalid in (None, "", "  ", 0):
            thread = source()
            thread["turns"][0]["id"] = invalid
            with self.assertRaises(ModelError):
                chat.verify(thread, "starter")
