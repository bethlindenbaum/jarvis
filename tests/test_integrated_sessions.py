import io
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch, AsyncMock, Mock

import config
from benchmarks import discover_models
from wayne import brain
from wayne.memory import database
from wayne.providers import codex_chat as chat
from wayne.routing import trial
from wayne.routing.registry import Status


class SessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(database, "DATABASE_PATH", Path(folder)/"fixture.db"))
        with closing(database.connect_database()) as db:
            database.create_memories_table(db)
            database.save_memory(db, "preference", "favorite_color", "indigo")
            database.save_memory(db, "project", "current_project", "Kite")
            database.save_memory(db, "unclassified", "label", "do-not-send")
        self.enterContext(patch.object(chat, "STARTER")).read_text.return_value = "seed"
        self.connection = self.enterContext(patch.object(chat, "Connection", autospec=True))
        self.conn = self.connection.return_value
        self.conn.server = Mock(call=AsyncMock(return_value={"ordinaryUsageAllowed": True}))
        self.conn.model = "synthetic"
        self.cloud = brain.Reply("cloud answer", (8, 2), False)
        self.conn.ask.return_value = self.cloud
        self.enterContext(patch("wayne.routing.registry._local_status", return_value=Status.INSTALLED))
        self.local = self.enterContext(patch.object(brain.OllamaProvider, "generate", autospec=True,
                                                   return_value=brain.Reply("local answer", (5, 2), False)))

    async def play(self, profile, *lines):
        with patch("builtins.input", side_effect=[*lines, "/mode off"]), redirect_stdout(io.StringIO()) as out:
            await trial.run(profile)
        self.assertNotIn("Session interrupted", out.getvalue())
        return out.getvalue()

    async def test_consent_and_private_egress(self):
        for profile in ("intelligence", "efficiency"):
            await self.play(profile, "n")
        out = await self.play("private", "/routing reconnect", "/routing usage", "/routing codex",
                              "/share 1 question", "/codex hi", "my favorite color?", "private question")
        self.connection.assert_not_called()
        self.conn.server.call.assert_not_called()
        self.assertIn("local answer", out)
        self.assertTrue(all(c.args[0].local_only for c in self.local.call_args_list))

    async def test_automation_profiles(self):
        await self.play("intelligence", "y", "hi", "Any thoughts?", "Explain CPUs", "Why?")
        self.assertEqual(self.conn.ask.await_count, 4)
        self.assertEqual(len(self.conn.ask.await_args.args[0]), 7)
        self.local.assert_not_called()
        self.conn.ask.reset_mock()
        await self.play("efficiency", "y", "hi", "Any thoughts?", "Explain CPUs", "Why?")
        self.assertEqual(self.conn.ask.await_count, 3)
        self.local.assert_called_once()
        self.assertNotIn("local answer", str(self.conn.ask.await_args_list))

    async def test_persistent_update_and_memory_isolation(self):
        await self.play("private", "my favorite color is teal", "y")
        out = await self.play("intelligence", "y", "What is my favorite color?",
                              "What am I working on?", "/memory", "Explain transistors", "/history")
        self.assertIn("teal", out)
        self.assertIn("Kite", out)
        self.conn.ask.assert_awaited_once_with([dict(role="user", content="Explain transistors")])

    async def test_share_excludes_history_and_is_not_reused(self):
        self.conn.ask.side_effect = [self.cloud, brain.Reply("one-time-only", (1,1), False), self.cloud]
        out = await self.play("intelligence", "y", "Explain RAM", "/share 1 suggest paint",
                              "y", "Why?", "/history")
        requests = [c.args[0] for c in self.conn.ask.await_args_list]
        self.assertEqual([len(r) for r in requests], [1, 1, 3])
        self.assertNotIn("RAM", str(requests[1]))
        self.assertIn("indigo", str(requests[1]))
        self.assertNotIn("Kite", str(requests[1]))
        self.assertNotIn("indigo", str(requests[-1]))
        self.assertEqual(out.count("one-time-only"), 1)

    async def test_denial_unknown_category_and_pinned_local(self):
        out = await self.play("intelligence", "y", "/share 1 question", "n",
                              "/share 3 question", "/routing ollama", "/share 2 question")
        self.assertNotIn("do-not-send", out)
        self.conn.ask.assert_not_called()
        with patch.object(config, "ROUTING", replace(config.ROUTING, saved_preferences="local_only")):
            out = await self.play("intelligence", "y", "/share 1 question", "/share 2 question", "y")
        self.assertNotIn("indigo", out)
        self.conn.ask.assert_awaited_once()
        self.assertIn("Kite", str(self.conn.ask.await_args))

    async def test_action_approval_and_dialogue_boundary(self):
        out = await self.play("efficiency", "y", "Read Falcon/README.md", "n",
                              "Read Falcon/README.md", "y", "/actions", "delete Falcon/README.md",
                              "/tokens", "Any thoughts?")
        self.assertIn("Simulation cancelled", out)
        self.assertIn("Simulated read verified", out)
        self.conn.ask.assert_awaited_once_with([dict(role="user", content="Any thoughts?")])
        self.local.assert_not_called()

    async def test_proposal_review_and_clarification(self):
        with patch("wayne.actions.review.local") as review:
            out = await self.play("intelligence", "y", "/propose Read the Falcon file.",
                                  "the alu source", "n", "/review falcon", "/history")
        review.assert_called_once_with("/review falcon")
        self.assertIn("Read cancelled", out)
        self.conn.ask.assert_not_called()

    async def test_outage_and_reconnect_do_not_replay(self):
        self.conn.ask.side_effect = [self.cloud, TimeoutError(), self.cloud]
        out = await self.play("intelligence", "y", "Explain CPUs", "Go deeper",
                              "/routing reconnect", "Why?")
        self.assertIn("not replayed", out)
        self.assertNotIn("Go deeper", str(self.conn.ask.await_args))
        self.assertIn("Explain CPUs", str(self.conn.ask.await_args))
        self.local.assert_not_called()

    async def test_downgrade_requires_approval(self):
        self.conn.connect.side_effect = OSError()
        await self.play("intelligence", "y", "Explain CPUs", "n", "Any thoughts?", "y")
        self.local.assert_called_once()
        self.assertNotIn("CPUs", str(self.local.call_args))
        self.conn.ask.assert_not_called()

    async def test_metadata_pagination_and_model_mismatch(self):
        model = dict(model="test", defaultReasoningEffort="low", isDefault=True,
                     supportedReasoningEfforts=[dict(reasoningEffort="low")])
        server = Mock(call=AsyncMock(side_effect=[
            dict(data=[dict(model, hidden=True)], nextCursor="page"),
            dict(data=[model], nextCursor=None)]))
        self.assertEqual(await discover_models.catalog(server), {"test": ("low", ["low"], True)})
        server.call = AsyncMock(return_value={"model": "another"})
        with self.assertRaises(brain.ModelError):
            await chat.prepare(server, "id", "tmp", model="test")
        server.call.assert_awaited_once()

    async def test_followup_with_format_instruction_preserves_corrected_operands(self):
        from benchmarks.session_comparison import QUESTIONS
        for profile in ("intelligence", "efficiency"):
            for question in ("Why? Explain in one sentence.", "Why not? Be brief.", "Why?"):
                with self.subTest(profile=profile, question=question):
                    self.conn.ask.reset_mock()
                    out = await self.play(profile, "y", *QUESTIONS[:5], question, *QUESTIONS[6:8])
                    self.assertIn("[Resume: Codex]", out)
                    messages = self.conn.ask.await_args.args[0]
                    self.assertEqual([m["content"] for m in messages[::2]],
                                     [*QUESTIONS[3:5], question, QUESTIONS[7]])
                    self.assertNotIn(QUESTIONS[6], str(messages))

    async def test_private_to_cloud_session_has_no_implicit_transfer(self):
        await self.play("private", "I call this design snowdrop")
        await self.play("intelligence", "yes", "Any thoughts?")
        self.conn.ask.assert_awaited_once_with([dict(role="user", content="Any thoughts?")])

    async def test_profile_overrides_still_preview_and_refuse_transfers(self):
        out = await self.play("intelligence", "y", "/ollama Explain CPUs", "/codex Why?", "n",
                              "Why?", "/codex Why?", "y")
        self.assertIn("Transfer cancelled", out)
        self.assertEqual(self.local.call_count, 2)
        self.conn.ask.assert_awaited_once()
        self.assertEqual(len(self.conn.ask.await_args.args[0]), 5)

    async def test_private_stays_local_even_when_server_missing(self):
        with patch("wayne.routing.registry._local_status", return_value=Status.UNAVAILABLE):
            out = await self.play("private", "Explain a circuit", "Hello")
        self.assertIn("Nothing sent", out)
        self.local.assert_not_called()
        self.connection.assert_not_called()

    async def test_mixed_transcript_is_local_display_only_and_clear_removes_it(self):
        out = await self.play("efficiency", "y", "hello", "Explain current", "/history",
                              "/clear", "/history", "Explain RAM")
        self.assertIn("Completed exchanges: 2", out)
        self.assertIn("Completed exchanges: 0", out)
        self.assertNotIn("local answer", str(self.conn.ask.await_args_list))
        self.assertEqual(self.conn.ask.await_args.args[0], [dict(role="user", content="Explain RAM")])

    async def test_failed_share_isolated_on_reconnect(self):
        self.conn.ask.side_effect = [self.cloud, TimeoutError(), self.cloud]
        out = await self.play("intelligence", "y", "Explain CPUs", "/share 1 pick paint",
                              "y", "/routing reconnect", "Why?", "/history")
        self.assertIn("Share failed", out)
        self.assertEqual(self.conn.ask.await_count, 3)
        self.assertNotIn("indigo", str(self.conn.ask.await_args))
        self.assertIn("Explain CPUs", str(self.conn.ask.await_args))

    async def test_unavailable_allowance_blocks_share(self):
        self.conn.server.call.return_value = {"ordinaryUsageAllowed": None}
        out = await self.play("intelligence", "y", "/share 1 choose")
        self.assertIn("Could not verify", out)
        self.assertNotIn("indigo", out)
        self.conn.ask.assert_not_called()

    async def test_new_sessions_are_bounded(self):
        out = await self.play("intelligence", "yes", *[f"test {n}" for n in range(55)], "/history")
        self.assertIn("Completed exchanges: 50", out)
        self.assertLessEqual(len(self.conn.ask.await_args.args[0]), 1+2*config.CODEX_HISTORY_PAIRS)

    async def test_auto_does_not_consume_real_commands_as_prompts(self):
        out = await self.play("efficiency", "y", "/routing status", "/mode status",
                              "/mode not-a-mode", "/tokens", "/context", "/memories", "/clear")
        self.assertIn("indigo", out)
        self.conn.ask.assert_not_called()
        self.local.assert_not_called()

    async def test_compare_all_policies_offline(self):
        from benchmarks import session_comparison as comparison
        self.conn.server.call.return_value = dict(ordinaryUsageAllowed=True, rateLimits={"primary": {"usedPercent": 30}})
        async def connect(*, model=None):
            self.conn.model = model or "synthetic"
        self.conn.connect.side_effect = connect
        self.conn.turn = "seed"
        self.conn.tid = "starter"
        with patch.object(chat, "sample", return_value=self.cloud), \
                redirect_stdout(io.StringIO()), patch.object(brain.OllamaProvider, "generate",
                                                           lambda *a, **k: self.cloud):
            for policy in comparison.POLICIES:
                rows = await comparison.compare(policy, io.StringIO())
                self.assertEqual(len(rows), 11)
                self.assertEqual(rows[7]["pairs"], 7 if policy == "codex" else 3)
                self.assertEqual(sum(r["model"] == "ollama" for r in rows),
                                 4 if policy == "efficiency" else 0)
                if policy == "two-model":
                    self.assertEqual({r["model"] for r in rows}, {"gpt-6-luna", "synthetic"})
                if policy == "adaptive":
                    self.assertEqual({r["effort"] for r in rows}, {"low", "high"})

    async def test_private_never_polls_or_accepts_cloud_overrides(self):
        out = await self.play("private", "/provider", "/share 1 test", "/mode intelligence",
                              "/routing auto", "/codex please", "Explain RAM")
        self.assertIn("Codex: disconnected", out)
        self.conn.server.call.assert_not_called()
        self.connection.assert_not_called()
        self.local.assert_called_once()

    async def test_unknown_model_and_repeated_cursor_stop_discovery(self):
        server = Mock(call=AsyncMock(return_value=dict(data=[], nextCursor="repeat")))
        with self.assertRaises(ValueError):
            await discover_models.catalog(server)
        self.assertEqual(server.call.await_count, 2)


    async def test_legacy_provider_aliases_are_pins_and_do_not_bypass_private(self):
        await self.play("private", "/provider codex", "Hello")
        self.connection.assert_not_called()
        self.local.reset_mock()
        await self.play("efficiency", "y", "/provider codex", "hi",
                        "/provider ollama", "Explain RAM", "/routing auto", "Any thoughts?")
        self.assertEqual(self.conn.ask.await_count, 2)
        self.local.assert_called_once()
        self.assertNotIn("RAM", str(self.conn.ask.await_args_list))

    async def test_local_preference_is_not_a_conversation_or_cloud_permission(self):
        await self.play("efficiency", "y", "My favorite animal is a turtle", "n",
                        "what is my favorite animal", "Any thoughts?")
        self.conn.ask.assert_awaited_once_with([dict(role="user", content="Any thoughts?")])
        with closing(database.connect_database()) as db:
            self.assertNotIn("turtle", str(database.list_memories(db)))

    async def test_clear_resets_dialogue_but_keeps_memory_and_pinned_mode(self):
        out = await self.play("efficiency", "y", "/routing codex", "hi", "/clear",
                              "what is my favorite color", "/history", "hello")
        self.assertIn("indigo", out)
        self.assertIn("Completed exchanges: 0", out)
        self.assertEqual(self.conn.ask.await_count, 2)
        self.assertEqual(len(self.conn.ask.await_args.args[0]), 1)


class EntryTests(unittest.TestCase):
    def test_startup_selection(self):
        from wayne.routing.modes import startup
        self.assertEqual(startup([], interactive=True), config.STARTUP_MODE)
        self.assertEqual(startup([], interactive=False), "local")
        for name in ("private", "efficiency", "local", "intelligence"):
            self.assertEqual(startup(["--mode", name], interactive=False), name)

    def test_interactive_startup_deny_then_manual(self):
        import runpy
        with patch("sys.stdin.isatty", return_value=True), patch("sys.argv", ["main.py"]), \
                patch("builtins.input", side_effect=["n", "/provider", "exit"]), \
                patch.object(chat, "Connection") as connection, \
                patch("wayne.memory.session_summary.save_session"), redirect_stdout(io.StringIO()) as out:
            runpy.run_path(str(Path(__file__).resolve().parents[1]/"main.py"), run_name="__main__")
        connection.assert_not_called()
        self.assertIn("Chat: ollama", out.getvalue())
