import io
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from unittest.mock import patch

import config
from wayne import brain
from wayne.routing import trial
from wayne.routing.registry import Status


class TrialTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(trial.codex_chat, "STARTER")).read_text.return_value = "seed"
        self.conn = self.enterContext(patch.object(trial.codex_chat, "Connection", autospec=True)).return_value
        self.conn.server = object()
        self.conn.model = "test"
        self.conn.ask.return_value = brain.Reply("cloud-only", (1, 1), False)
        self.status = self.enterContext(patch("wayne.routing.registry._local_status",
                                              return_value=Status.INSTALLED))
        self.local = self.enterContext(patch.object(brain.OllamaProvider, "generate", autospec=True,
                                                   return_value=brain.Reply("local-only", (1, 1), False)))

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
        self.assertNotIn("local-only", str(prompts))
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
        out = await self.play("y", "Any thoughts?")
        self.assertNotIn("secret-error", out)
        self.conn.ask.assert_awaited_once()
        self.local.assert_not_called()
        self.conn.close.assert_awaited_once()

    async def test_blocked_and_clear(self):
        self.conn.server = None
        out = await self.play("y", "explain a CPU", "/routing off")
        self.assertIn("Nothing sent", out)
        self.local.assert_not_called()
        self.conn.server = object()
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
        self.assertNotIn("local-only", str(self.conn.ask.await_args_list))

    async def test_override_cannot_force_handoff(self):
        out = await self.play("y", "Explain circuits", "/ollama Why?", "Why?",
                              "/routing ollama", "Go deeper", "New topic: explain RAM", "exit")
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
