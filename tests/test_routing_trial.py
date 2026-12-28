import io
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from unittest.mock import AsyncMock, Mock, patch

import config
from wayne import brain
from wayne.routing import trial
from wayne.routing.registry import Status


class TrialTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(trial.codex_chat, "STARTER")).read_text.return_value = "seed"
        self.conn = self.enterContext(patch.object(trial.codex_chat, "Connection", autospec=True)).return_value
        self.conn.server = Mock(call=AsyncMock(return_value={}))
        self.conn.model = "test"
        self.conn.ask.return_value = brain.Reply("cloud-only", (1, 1), False)
        self.status = self.enterContext(patch("wayne.routing.registry._local_status",
                                              return_value=Status.INSTALLED))
        self.local = self.enterContext(patch.object(brain.OllamaProvider, "generate", autospec=True,
                                                   return_value=brain.Reply("local-reply", (1, 1), False)))

    async def play(self, *lines):
        with patch("builtins.input", side_effect=lines), redirect_stdout(io.StringIO()) as out:
            await trial.run()
        return out.getvalue()

    async def test_consent_before_connect(self):
        await self.play("n")
        with patch.object(config, "ROUTING", replace(config.ROUTING, cloud_chat="never")):
            await self.play()
        self.conn.connect.assert_not_called()
        self.status.assert_not_called()

    async def test_switches_and_followup(self):
        out = await self.play("yes", "hi", "Any thoughts?", "why?", "thanks",
                              "Explain processors", "/routing off")
        self.assertEqual(out.count("New context."), 3)
        self.assertEqual(self.local.call_count, 2)
        for call in self.local.call_args_list:
            self.assertTrue(call.args[0].local_only)
            self.assertEqual(len(call.args[1]), 2)
        prompts = [call.args[0] for call in self.conn.ask.await_args_list]
        self.assertEqual([len(p) for p in prompts], [1, 3, 1])
        self.assertEqual(prompts[0][0]["content"], "Any thoughts?")
        self.assertEqual(prompts[1][1]["content"], "cloud-only")
        self.assertNotIn("local-reply", str(prompts))
        self.conn.close.assert_awaited_once()

    async def test_restricted_and_commands(self):
        await self.play("y", "/share 1 why", "/memories", "/provider codex",
                        "private question", "my favorite number is 17", "Read Falcon/README.md",
                        "keep this local only", "my API key is abc", "/routing off")
        self.status.assert_not_called()
        self.local.assert_not_called()
        self.conn.ask.assert_not_called()

    async def test_failure_never_replays(self):
        self.conn.ask.side_effect = brain.ModelError("secret-error")
        out = await self.play("y", "Any thoughts?", "exit")
        self.assertNotIn("secret-error", out)
        self.conn.ask.assert_awaited_once()
        self.local.assert_not_called()
        self.conn.close.assert_awaited_once()

    async def test_blocked_and_clear(self):
        self.conn.server = None
        out = await self.play("y", "explain a CPU", "n", "/routing off")
        self.assertIn("Nothing sent", out)
        self.local.assert_not_called()
        self.conn.server = Mock(call=AsyncMock(return_value={}))
        await self.play("y", "explain a CPU", "/clear", "Why?", "x"*30000, "exit")
        self.assertEqual([len(c.args[0]) for c in self.conn.ask.await_args_list], [1, 1])

    async def test_manual_selection_persists_until_auto(self):
        out = await self.play("y", "/routing Ollama", "Explain logic gates", "Why?",
                              "/clear", "/routing status", "Any thoughts?",
                              "/routing codex", "hello", "/routing auto", "hello", "exit")
        self.assertEqual(out.count("[Manual: Ollama]"), 3)
        self.assertEqual(out.count("Trial routing: Ollama"), 2)
        self.assertIn("[Manual: Codex]", out)
        self.assertIn("[Auto: Ollama]", out)
        self.conn.ask.assert_awaited_once_with([dict(role="user", content="hello")])
        self.assertEqual(self.local.call_count, 4)

    async def test_once_strips_command_and_resumes_auto(self):
        out = await self.play("y", "/codex hello", "hello", "/ollama Explain CPUs",
                              "Why?", "Any thoughts?", "exit")
        self.assertIn("[Once: Codex]", out)
        self.assertIn("[Once: Ollama]", out)
        self.assertEqual(out.count("[Auto: Ollama]"), 2)
        self.assertIn("[Auto: Codex]", out)
        self.assertEqual(self.conn.ask.await_args_list[0].args[0][0]["content"], "hello")
        self.assertEqual(self.local.call_args_list[1].args[1][-1]["content"], "Explain CPUs")
        self.assertNotIn("local-reply", str(self.conn.ask.await_args_list))

    async def test_override_cannot_force_handoff(self):
        out = await self.play("y", "Explain circuits", "/ollama Why?", "n", "Why?",
                              "/routing ollama", "Go deeper", "n", "New topic: explain RAM", "exit")
        self.assertEqual(out.count("needs the previous Codex chat"), 2)
        self.assertEqual(self.conn.ask.await_count, 2)
        self.assertEqual(len(self.conn.ask.await_args.args[0]), 3)
        self.local.assert_called_once()
        self.assertNotIn("cloud-only", str(self.local.call_args))

    async def test_override_never_falls_back(self):
        self.conn.server = None
        self.status.return_value = Status.UNAVAILABLE
        out = await self.play("y", "/codex hello", "/routing ollama", "Explain RAM", "exit")
        self.assertEqual(out.count("unavailable or ineligible"), 2)
        self.local.assert_not_called()
        self.conn.ask.assert_not_called()

    async def test_invalid_and_restricted_overrides_never_dispatch(self):
        await self.play("y", "/codex", "/ollama", "/codex /share 1 question",
                        "/codex   private example", "/codex read Falcon/README.md",
                        "/routing codex hello", "/routing ollama", "/codex hello",
                        "/routing codex", "my password is abc", "/routing off")
        self.status.assert_not_called()
        self.local.assert_not_called()
        self.conn.ask.assert_not_called()

    async def test_rapid_switches_never_restore_old_provider_history(self):
        cycle = ["hello", "Explain a CPU", "Why?", "thanks", "Any thoughts?",
                 "/routing ollama", "New topic: explain RAM", "/routing auto", "Why?",
                 "/clear", "/codex hello", "/ollama hello"]
        out = await self.play("y", *(cycle * 40), "exit")
        self.assertEqual(self.status.call_count, 360)
        self.assertEqual(self.conn.ask.await_count, 160)
        self.assertEqual(self.local.call_count, 200)
        self.assertEqual(out.count("Trial cleared."), 40)
        for i, call in enumerate(self.conn.ask.await_args_list):
            self.assertEqual(len(call.args[0]), [1, 3, 1, 1][i % 4])
            self.assertNotIn("local-reply", str(call))
        for i, call in enumerate(self.local.call_args_list):
            # The next cycle begins on the same local provider that ended the last.
            expected = 4 if i and i % 5 in (0, 3) else 2
            self.assertEqual(len(call.args[1]), expected)
            self.assertNotIn("cloud-only", str(call))

    async def test_long_chats_bound_history_and_preserve_pairs(self):
        import json
        turns = ["topic " + str(i) + " 🧭" * 90 for i in range(60)]
        await self.play("y", "/routing ollama", *turns, "/routing codex", *turns, "exit")
        for cloud, calls in [(True, self.conn.ask.await_args_list), (False, self.local.call_args_list)]:
            self.assertEqual(len(calls), len(turns))
            for i, call in enumerate(calls):
                if cloud:
                    messages = call.args[0]
                    size = len(json.dumps(messages, ensure_ascii=False).encode())
                    self.assertLessEqual(size, config.CODEX_DIALOGUE_BYTES)
                    self.assertLessEqual(len(messages), 2 * config.CODEX_HISTORY_PAIRS + 1)
                else:
                    request = call.args[1]
                    self.assertLessEqual(sum(brain.input_bound(m["content"]) for m in request),
                                         config.INPUT_BUDGET)
                    messages = request[1:]
                self.assertEqual([m["role"] for m in messages],
                                 ["user", "assistant"] * (len(messages)//2) + ["user"])
                self.assertEqual([m["content"] for m in messages[::2]],
                                 turns[i-len(messages)//2:i+1])

    async def test_unavailable_then_restored_without_replay(self):
        self.status.side_effect = [Status.INSTALLED, Status.UNAVAILABLE, Status.INSTALLED]
        out = await self.play("y", "/ollama Explain CPUs", "Why?", "Go deeper", "exit")
        self.assertIn("Nothing sent", out)
        self.conn.ask.assert_not_called()
        self.assertEqual(self.local.call_count, 2)
        self.assertNotIn("Why?", str(self.local.call_args))
        self.assertIn("Explain CPUs", str(self.local.call_args))

    async def test_private_markers_survive_spacing_and_unicode_variants(self):
        await self.play("y", "/codex local-only question", "LOCAL   ONLY question",
                        "do   not send to OpenAI", "my API\tkey is fake",
                        "don’t   send this", "ｐｒｉｖａｔｅ question",
                        "pri\u200bvate", "／share 1 hello", "Keep this local",
                        "never upload this", "no cloud please", "exit")
        self.conn.ask.assert_not_called()
        self.local.assert_not_called()

    async def test_context_overflow_cannot_turn_follow_up_into_standalone(self):
        for provider in ("codex", "ollama"):
            with self.subTest(provider=provider):
                self.local.reset_mock()
                self.conn.ask.reset_mock()
                huge = brain.Reply("x" * 30000, (1, 1), True)
                self.conn.ask.return_value = self.local.return_value = huge
                out = await self.play("y", "/routing " + provider, "Explain RAM", "Why?",
                                      "/clear", "hello", "exit")
                self.assertIn("Insufficient context", out)
                self.assertEqual(self.conn.ask.await_count + self.local.call_count, 2)

    async def test_local_failure_does_not_escalate_or_expose_exception(self):
        self.local.side_effect = brain.ModelError("sensitive error")
        out = await self.play("y", "/ollama Explain a CPU", "exit")
        self.assertNotIn("sensitive error", out)
        self.local.assert_called_once()
        self.conn.ask.assert_not_called()
        self.conn.close.assert_awaited_once()

    async def test_screening_preserves_approved_text_and_excludes_rejected_turns(self):
        text = "Compare  ５² and  25"
        await self.play("y", "/codex " + text, "private marker", "x"*50000, "Why?", "exit")
        self.assertEqual(self.conn.ask.await_count, 2)
        self.assertEqual(self.conn.ask.await_args.args[0], [
            dict(role="user", content=text), dict(role="assistant", content="cloud-only"),
            dict(role="user", content="Why?")])

    async def test_trial_interrupt_releases_connection_and_forgets_manual_mode(self):
        await self.play("y", "/routing codex", "hello", KeyboardInterrupt())
        self.conn.close.assert_awaited_once()
        out = await self.play("y", "hello", EOFError())
        self.assertIn("[Auto: Ollama]", out)
        self.assertEqual(self.conn.close.await_count, 2)
        self.conn.ask.assert_awaited_once()
        self.assertEqual(len(self.local.call_args.args[1]), 2)

    async def test_approved_topic_preserves_correction_and_excludes_detour(self):
        out = await self.play("y", "/routing ollama", "hello", "Explain an 8-bit adder",
                              "Actually, make it 16-bit", "/routing codex", "What is its width now?", "y",
                              "Go deeper", "exit")
        self.assertIn("Proposed dialogue for Codex (OpenAI)", out)
        self.assertIn("Approved context.", out)
        first, second = [c.args[0] for c in self.conn.ask.await_args_list]
        self.assertEqual([m["content"] for m in first], [
            "Explain an 8-bit adder", "local-reply", "Actually, make it 16-bit",
            "local-reply", "What is its width now?"])
        self.assertEqual([m["role"] for m in first], ["user", "assistant"] * 2 + ["user"])
        self.assertEqual(second[:-2], first)
        self.assertNotIn("hello", out)

    async def test_reverse_transfer_needs_new_permission(self):
        out = await self.play("y", "Explain circuits", "/ollama Why?", "yes",
                              "/codex Go deeper", "n", "Why?", "exit")
        self.assertIn("Transfer cancelled", out)
        self.conn.ask.assert_awaited_once()
        self.assertEqual(self.local.call_count, 2)
        self.assertEqual(self.local.call_args_list[0].args[1][2]["content"], "cloud-only")
        self.assertNotIn("Go deeper", str(self.local.call_args))

    async def test_sensitive_reply_cannot_cross_providers(self):
        self.local.return_value = brain.Reply("private marker", (1, 1), False)
        out = await self.play("y", "/ollama Explain circuits", "/codex Why?", "exit")
        self.assertIn("outside trial sharing rules", out)
        self.conn.ask.assert_not_called()

    async def test_transfer_does_not_drop_earlier_corrections_to_fit(self):
        self.conn.ask.return_value = brain.Reply("x"*4000, (1, 1), False)
        out = await self.play("y", "Explain CPUs", "Actually use ARM", "/ollama Why?", "exit")
        self.assertIn("full topic cannot fit", out)
        self.local.assert_not_called()

    async def test_declined_cloud_transfer_keeps_local_context(self):
        out = await self.play("y", "/ollama Explain RAM", "/codex Why?", "",
                              "Go deeper", "/clear", "/codex Why?", "exit")
        self.assertIn("Transfer cancelled", out)
        self.assertIn("Explain RAM", str(self.local.call_args))
        self.conn.ask.assert_awaited_once_with([dict(role="user", content="Why?")])

    async def test_usage_read_only_shows_window_and_hides_account(self):
        self.conn.server.call.return_value = dict(
            ordinaryUsageAllowed=True, accountId="never-print",
            rateLimitsByLimitId={"codex": {"primary": {"usedPercent": 14},
                                           "secondary": {"usedPercent": 94}}})
        out = await self.play("y", "/routing usage", "Any thoughts?", "n",
                              "Any thoughts?", "y", "exit")
        self.assertIn("6%", out)
        self.assertNotIn("never-print", out)
        self.conn.ask.assert_awaited_once()
        self.local.assert_not_called()
        for call in self.conn.server.call.await_args_list:
            self.assertEqual(call.args, ("account/rateLimits/read",))
            self.assertFalse(call.kwargs)

    async def test_usage_block_survives_unknown_and_only_explicit_recovery_unblocks(self):
        self.conn.server.call.side_effect = [
            {"ordinaryUsageAllowed": False}, {"ordinaryUsageAllowed": None,
             "rateLimits": {"primary": {"usedPercent": 0, "resetsAt": 1}}},
            {"ordinaryUsageAllowed": True}]
        out = await self.play("y", "Explain CPUs", "n", "/codex hello",
                              "Explain circuits", "exit")
        self.assertEqual(out.count("usage: blocked"), 2)
        self.local.assert_not_called()
        self.conn.ask.assert_awaited_once_with([dict(role="user", content="Explain circuits")])

    async def test_outage_start_and_explicit_downgrade(self):
        self.conn.connect.side_effect = OSError("private-error")
        out = await self.play("y", "hello", "Any thoughts?", "n", "Explain CPUs", "yes",
                              "/codex hello", "exit")
        self.assertNotIn("private-error", out)
        self.assertEqual(self.local.call_count, 2)
        self.assertNotIn("Any thoughts?", str(self.local.call_args))
        self.conn.ask.assert_not_called()

    async def test_rate_limit_reconnect_keeps_context_without_replay(self):
        from wayne.providers.codex_adapter import rpc_error
        reply = brain.Reply("first answer", (1, 1), False)
        self.conn.ask.side_effect = [reply, rpc_error("thread/sample", {"code": 429}), reply]
        out = await self.play("y", "Explain CPUs", "Give me more", "/routing reconnect",
                              "Why?", "exit")
        self.assertIn("rate limited", out)
        self.assertEqual(self.conn.connect.await_count, 2)
        self.assertEqual(self.conn.ask.await_count, 3)
        self.assertEqual([m["content"] for m in self.conn.ask.await_args.args[0]],
                         ["Explain CPUs", "first answer", "Why?"])
        self.local.assert_not_called()

    async def test_usage_check_timeout_no_silent_downgrade(self):
        self.conn.server.call.side_effect = TimeoutError()
        out = await self.play("y", "Any thoughts?", "n", "hello", "exit")
        self.assertIn("timed out", out)
        self.conn.ask.assert_not_called()
        self.local.assert_called_once()
        self.assertNotIn("Any thoughts?", str(self.local.call_args))

    async def test_local_timeout_keeps_trial_alive(self):
        self.local.side_effect = [TimeoutError(), brain.Reply("back", (1, 1), False)]
        out = await self.play("y", "/ollama Explain CPUs", "hi", "exit")
        self.assertIn("not replayed", out)
        self.assertEqual(self.local.call_count, 2)
        self.assertEqual(self.local.call_args.args[0].timeout, 120)
        self.assertNotIn("Explain CPUs", str(self.local.call_args))
        self.conn.ask.assert_not_called()

    async def test_return_restores_correction_but_not_local_detour(self):
        out = await self.play("y", "Explain an 8-bit CPU", "Actually, make it 16-bit",
                              "Quick detour. Hello", "thanks", "Back to the CPU. What width?",
                              "Why?", "exit")
        self.assertIn("[Resume: Codex]", out)
        prompts = [call.args[0] for call in self.conn.ask.await_args_list]
        self.assertEqual([len(p) for p in prompts], [1, 3, 5, 7])
        self.assertIn("16-bit", str(prompts[-1]))
        self.assertNotIn("local-reply", str(prompts))
        self.assertNotIn("detour", str(prompts))

    async def test_clear_new_topic_and_expiry_forget_pause(self):
        for end in (["/clear"], ["New topic: hello"], ["thanks", "hello"], ["Explain RAM"]):
            with self.subTest(end=end):
                out = await self.play("y", "Explain circuits", "Quick detour. Hello",
                                      *end, "/back Why?", "exit")
                self.assertIn("Nothing sent", out)
                self.assertNotIn("[Resume:", out)

    async def test_local_origin_stays_local_and_manual_conflict_pauses(self):
        out = await self.play("y", "/ollama Explain CPUs", "/codex Quick detour. Hello",
                              "/routing codex", "/back Why?", "/routing auto", "/back Why?", "exit")
        self.assertIn("Paused topic belongs to Ollama", out)
        self.assertIn("[Resume: Ollama]", out)
        self.assertNotIn("CPUs", str(self.conn.ask.await_args_list))
        self.assertIn("CPUs", str(self.local.call_args))
        self.assertNotIn("cloud-only", str(self.local.call_args))

    async def test_no_restore_of_previously_transferred_topic(self):
        out = await self.play("y", "Explain CPUs", "/ollama Why?", "y",
                              "/codex Quick detour. Hello", "/back Why?", "exit")
        self.assertNotIn("[Resume:", out)
        self.assertIn("Nothing sent", out)

    async def test_declining_low_allowance_keeps_paused_lesson(self):
        self.conn.server.call.side_effect = [
            {}, {"ordinaryUsageAllowed": True, "rateLimits": {"primary": {"usedPercent": 96}}}, {}]
        out = await self.play("y", "Explain RAM", "Quick detour. Hi", "/back Why?", "n",
                              "/back Go deeper", "exit")
        self.assertIn("Nothing sent", out)
        self.assertEqual(self.conn.ask.await_count, 2)
        self.assertNotIn("Why?", str(self.conn.ask.await_args_list))
        self.assertIn("Explain RAM", str(self.conn.ask.await_args))

    async def test_pause_requires_complete_bounded_topic(self):
        out = await self.play("y", "Explain RAM", *(["Why?"] * 6), "Quick detour. Hi",
                              "/back Go deeper", "exit")
        self.assertIn("Nothing sent", out)
        self.assertEqual(self.conn.ask.await_count, 7)

    async def test_same_provider_aside_is_separate(self):
        await self.play("y", "Explain RAM", "Side question. Compare CPUs", "/back Why?", "exit")
        prompts = [call.args[0] for call in self.conn.ask.await_args_list]
        self.assertEqual([len(p) for p in prompts], [1, 1, 3])
        self.assertNotIn("CPUs", str(prompts[-1]))

    async def test_natural_returns_restore_only_the_lesson(self):
        for question in ("Where were we?", "Can we pick up where we left off?",
                         "Where did we leave off?", "What were we talking about again?",
                         "Okay, let’s get back to it.",
                         "Anyway, back to CPUs. What width?", "Let's get back to that processor.",
                         "Okay, let's continue the lesson.", "Back to the CPU. What width?"):
            with self.subTest(question=question):
                self.conn.ask.reset_mock()
                await self.play("y", "Explain an 8-bit CPU processor", "Actually, use 16 bits",
                                "Thanks", question, "exit")
                prompt = self.conn.ask.await_args.args[0]
                self.assertEqual(len(prompt), 5)
                self.assertIn("16 bits", str(prompt))
                self.assertNotIn("local-reply", str(prompt))

    async def test_false_returns_do_not_restore_a_cpu_lesson(self):
        for question in ("Back to the Future is a movie. Who directed it?",
                         "Where were we born?",
                         "Back to the garden. When should I plant peas?",
                         "How do I get back to the airport?",
                         "Forget that. Back to the CPU. Start over.",
                         "New topic: how does a battery work?"):
            with self.subTest(question=question):
                self.conn.ask.reset_mock()
                await self.play("y", "Explain CPUs", "thanks", question, "exit")
                self.assertEqual(self.conn.ask.await_args.args[0], [dict(role="user", content=question)])

    async def test_explicit_reset_separates_same_provider_context(self):
        for reset in ("Different subject.", "New topic:", "Switching gears.", "Start over."):
            with self.subTest(reset=reset):
                question = reset + " Explain photosynthesis."
                await self.play("y", "Explain a transistor", question, "exit")
                self.assertEqual(self.conn.ask.await_args.args[0], [dict(role="user", content=question)])

    async def test_conversational_aside_with_substantive_reply(self):
        for opening in ("By the way,", "On a side note,", "Quick aside:"):
            with self.subTest(opening=opening):
                self.conn.ask.reset_mock()
                await self.play("y", "Explain RAM", opening + " why is the sky blue?",
                                "Where were we?", "exit")
                prompts = [c.args[0] for c in self.conn.ask.await_args_list]
                self.assertEqual([len(p) for p in prompts], [1, 1, 3])
                self.assertNotIn("sky", str(prompts[-1]))
