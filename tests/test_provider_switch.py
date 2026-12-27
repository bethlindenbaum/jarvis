import io
import json
import runpy
import tempfile
from wayne.memory import database
from contextlib import closing
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import config
from wayne.providers import codex_chat as chat
from wayne.brain import ModelError, Reply


def source():
    return dict(id="starter", environments=[], turns=[dict(
        id="seed", status="completed", items=[
            dict(type="userMessage", content=[dict(text=chat.CHECK)]),
            dict(type="agentMessage", text="READY")])])


class SwitchingTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("wayne.memory.database.DATABASE_PATH", Path(folder) / "test.db"))
        with closing(database.connect_database()) as db:
            database.create_memories_table(db)
            database.save_memory(db, "preference", "favorite_color", "indigo")
            database.save_memory(db, "project", "current_project", "Kite 45")

    def run_chat(self, lines):
        out = io.StringIO()
        with patch("builtins.input", side_effect=lines), redirect_stdout(out), \
                patch("wayne.memory.session_summary.save_session"), patch("wayne.memory.saved_context.retrieve", return_value=(None, "")), \
                patch("wayne.brain.generate", return_value=Reply("local answer", (5, 2), False)), \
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
                if method == "account/rateLimits/read":
                    return {}
                self.assertEqual(method, "thread/sample")
                return dict(text="cloud answer", sourceTurnId="seed")
            server.call = AsyncMock(side_effect=call)
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        return state, out.getvalue(), server.call.call_args_list

    def test_trial_preserves_original_chat_and_excludes_local_context(self):
        with patch("wayne.routing.registry._local_status"):
            state, out, calls = self.run_chat([
                "local-marker", "/routing trial", "y", "trial-marker", "/routing off",
                "/history", "exit"])
        self.assertIn("[Auto: Codex]", out)
        self.assertIn("local-marker", str(state["messages"]))
        self.assertNotIn("trial-marker", str(state["messages"]))
        self.assertIn("trial-marker", str(calls))
        for marker in ("local-marker", "local answer", "indigo", "Kite 45"):
            self.assertNotIn(marker, str(calls))

    def test_observation_compares_without_switching_or_replaying(self):
        state, out, calls = self.run_chat([
            "hello", "/routing observe on", "Any thoughts?", "/routing observe status",
            "Why?", "/clear", "Why?", "/provider codex", "y", "hi",
            "/memories", "/provider ollama", "hello", "/routing observe off", "hello", "exit"])
        self.assertEqual(out.count("[Preview:"), 5)
        self.assertEqual(out.count("[Preview: Codex | Actual: Ollama]"), 2)
        self.assertIn("[Preview: Ollama | Actual: Ollama] Keep this follow-up", out)
        self.assertIn("[Preview: Ollama | Actual: Codex]", out)
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 1)
        for marker in ("[Preview:", "/routing", "Any thoughts?"):
            self.assertNotIn(marker, str(calls))
            self.assertNotIn(marker, str(state["messages"]))
        self.assertIsNone(state["observer"].previous)

    def test_observation_does_not_echo_or_retain_input(self):
        state, out, calls = self.run_chat([
            "/routing observe typo", "hello", "/routing observe on",
            "private-marker", "exit"])
        self.assertFalse(calls)
        self.assertEqual(out.count("[Preview:"), 1)
        self.assertNotIn("private-marker", out + repr(state["observer"]))

    def test_simulation_is_local_in_both_modes(self):
        state, out, calls = self.run_chat([
            "/simulate read Falcon/README.md", "y", "/history", "/provider codex", "y",
            "/simulate read Falcon/src/alu.py", KeyboardInterrupt(),
            "/simulate read Falcon/src/alu.py", "y", "hello", "/provider ollama", "exit"])
        self.assertEqual(out.count("Simulated read verified"), 2)
        self.assertEqual(out.count("Simulation cancelled"), 1)
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 1)
        for fragment in ("Falcon/", "def add8", "# Falcon"):
            self.assertNotIn(fragment, str(calls))
            self.assertNotIn(fragment, str(state["messages"]))
        self.assertEqual(out.count("def add8"), 1)
        self.assertEqual(out.count("# Falcon"), 1)
        self.assertIn("Completed exchanges: 0", out)

    def test_action_faults_are_local_and_chat_recovers(self):
        from dataclasses import replace
        from wayne.actions.registry import Operation, lookup

        spec = lookup(Operation.READ)
        command = "/simulate read Falcon/src/alu.py"
        for stage, notice in (("simulate", "Simulation failed"), ("verify", "could not be verified")):
            for start in ([], ["/provider codex", "y"]):
                with self.subTest(stage=stage, start=start):
                    fault = Mock(side_effect=RuntimeError("private diagnostic"))
                    broken = replace(spec, **{stage: fault})
                    with patch("wayne.actions.proposal.lookup", return_value=broken):
                        state, out, calls = self.run_chat([*start, command, "y", "hello", "exit"])
                    self.assertIn(notice, out)
                    self.assertIn("cloud answer" if start else "local answer", out)
                    fault.assert_called_once()
                    for fragment in ("private diagnostic", "def add8", "Traceback"):
                        self.assertNotIn(fragment, out)
                    for fragment in ("private diagnostic", "def add8", "Falcon/", notice):
                        self.assertNotIn(fragment, str(calls))
                        self.assertNotIn(fragment, str(state["messages"]))

    def test_approval_never_carries_across_chat_or_provider_switches(self):
        from dataclasses import replace
        from wayne.actions.registry import Operation, lookup

        spec = lookup(Operation.READ)
        read = Mock(wraps=spec.simulate)
        command = "/simulate read Falcon/src/alu.py"
        cycle = [command, "y", command, "n", "yes", "/provider codex", "y",
                 "yes", command, KeyboardInterrupt(), "yes", command, "n",
                 "/retry", "/provider ollama", "yes"]
        with patch("wayne.actions.proposal.lookup", return_value=replace(spec, simulate=read)):
            _, out, calls = self.run_chat(cycle * 20 + ["exit"])
            self.run_chat(["yes", command, "", "exit"])
        self.assertEqual(read.call_count, 20)
        self.assertEqual(out.count("Simulation cancelled"), 60)
        self.assertEqual(out.count("Simulated read verified"), 20)
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 40)
        self.assertNotIn("Falcon/", str(calls))
        self.assertNotIn("def add8", str(calls))

    def test_action_history_is_session_local_across_provider_changes(self):
        state, out, calls = self.run_chat([
            "/simulate read Private/one", "n", "/clear", "/provider codex", "y",
            "/actions", "/simulate read Private/two", "y", "hello",
            "/provider ollama", "/actions", "exit"])
        self.assertEqual(out.count("read Private/one | declined"), 2)
        self.assertEqual(out.count("read Private/two | approved"), 1)
        for fragment in ("Private/", "/actions", "declined | denied"):
            self.assertNotIn(fragment, str(calls))
            self.assertNotIn(fragment, str(state["messages"]))
        _, fresh, _ = self.run_chat(["/actions", "exit"])
        self.assertIn("No simulated actions", fresh)

    def test_conversational_simulation_stays_local_and_requires_new_approval(self):
        _, out, calls = self.run_chat([
            "Read the Falcon ALU file", "n", "/provider codex", "y",
            "Show me the Falcon file", "Read Falcon/README.md", "y",
            "Read Falcon/README.md", "n", "/actions", "hello", "exit"])
        self.assertEqual(out.count("Simulation only."), 3)
        self.assertEqual(out.count("Simulation cancelled."), 2)
        self.assertEqual(out.count("# Falcon"), 1)
        self.assertIn("Which simulated Falcon file", out)
        self.assertIn("Falcon/README.md | approved | simulated", out)
        self.assertNotIn("def add8", out)
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 1)
        self.assertNotIn("Falcon", str(calls))

    def test_unsupported_falcon_requests_stop_locally_in_both_modes(self):
        requests = ["delete Falcon/README.md", "Read Falcon/README.md and delete it.",
                    "Can you edit the Falcon ALU file?", "Run Falcon/src/alu.py"]
        with patch("wayne.actions.terminal.Simulation") as simulator:
            state, out, calls = self.run_chat([
                *requests, "/history", "/provider codex", "y", *requests,
                "/actions", "hello", "exit"])
        simulator.assert_not_called()
        self.assertEqual(out.count("No action was taken."), 2 * len(requests))
        self.assertIn("Completed exchanges: 0", out)
        self.assertIn("No simulated actions", out)
        self.assertNotIn("Falcon/", str(calls))
        self.assertNotIn("Falcon/", str(state["messages"]))
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 1)

    def test_clarification_does_not_cross_provider_switches(self):
        ask = "/propose Read the Falcon file."
        state, out, calls = self.run_chat([ask, "/provider codex", "y", "the alu source",
                                           ask, "/provider ollama", "the README", "exit"])
        self.assertNotIn("Proposed local read", out)
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 1)
        self.assertIn("the README", str(state["messages"]))

    def test_routing_preview_is_local_and_preserves_pending_choices(self):
        state, out, calls = self.run_chat([
            "/propose Read the Falcon file", "/routing private secret-local-123",
            "the README", "n", "/history", "/provider codex", "y",
            "/routing test secret-cloud-456", "hello", "/provider ollama",
            "/routing demo", "exit"])
        self.assertEqual(out.count("Offline simulation"), 3)
        self.assertIn("Proposed local read: Falcon/README.md", out)
        self.assertIn("Completed exchanges: 0", out)
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 1)
        for fragment in ("secret-local-123", "secret-cloud-456", "/routing"):
            self.assertNotIn(fragment, str(calls))
            self.assertNotIn(fragment, str(state["messages"]))
            self.assertNotIn(fragment, out)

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

    def test_local_answers_never_replayed(self):
        _, out, calls = self.run_chat(["/provider codex", "y", "/memories",
            "What's my favorite color?", "what am I working on?", "what are my recent projects",
            "hello", "/history", "exit"])
        self.assertIn("Wayne: indigo", out)
        self.assertIn("Current project: Kite 45", out)
        self.assertNotIn("indigo", str(calls))
        self.assertNotIn("Kite 45", str(calls))
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 1)

    def test_unknown_fact_and_denied_write_stay_local(self):
        _, out, calls = self.run_chat(["/provider codex", "y", "my favorite color is orange",
            "no", "what is my favorite color?", "what is my favorite food?", "exit"])
        self.assertIn("Wayne: indigo", out)
        self.assertIn("saved favorite food", out)
        self.assertFalse(any(c.args[0] == "thread/sample" for c in calls))

    def test_share_exactly_once(self):
        _, out, calls = self.run_chat(["/provider codex", "y", "prior", "/share 2 denied", "n",
            "/share 999 missing", "/share 1 suggest a palette", "y", "later", "exit"])
        prompts = [c.kwargs["prompt"] for c in calls if c.args[0] == "thread/sample"]
        self.assertEqual(len(prompts), 3)
        self.assertIn("indigo", prompts[1])
        self.assertNotIn("prior", prompts[1])
        self.assertNotIn("Kite 45", str(calls))
        self.assertNotIn("indigo", prompts[2])
        self.assertNotIn("palette", prompts[2])
        self.assertEqual(prompts[2].count("cloud answer"), 1)

    def test_save_confirmations_and_restart(self):
        _, _, calls = self.run_chat(["/provider codex", "y", "my favorite color is red", "n",
            "my favorite animal is a turtle", "y", "my favorite color is gold", "yes", "exit"])
        self.assertFalse(any(c.args[0] == "thread/sample" for c in calls))
        _, out, _ = self.run_chat(["/provider codex", "y", "/clear",
            "what's my favorite color", "what is my favorite animal", "exit"])
        self.assertIn("Wayne: gold", out)
        self.assertIn("Wayne: a turtle", out)

    def test_restart_preview_and_clear(self):
        self.run_chat(["private local text", "/handoff Build an ALU", "y", "exit"])
        _, out, calls = self.run_chat(["/provider codex", "y", "/resume", "n", "first",
            "/resume", "yes", "second", "/share 1 choose", "y", "third", "/clear", "fourth", "exit"])
        prompts = [c.kwargs["prompt"] for c in calls if c.args[0] == "thread/sample"]
        self.assertEqual([p.count("Build an ALU") for p in prompts], [0, 1, 0, 1, 0])
        self.assertNotIn("private local text", str(calls))
        self.assertIn("Handoff loaded", out)

    def test_handoff_after_share_uses_only_ordinary_user_text(self):
        state, out, _ = self.run_chat(["/provider codex", "yes", "ordinary prompt",
            "/memories", "what is my favorite color?", "/share 1 pick a palette", "yes",
            "/handoff", "yes", "/provider ollama", "/resume", "yes", "continue", "exit"])
        request = str(state["last_context"])
        self.assertIn("ordinary prompt", request)
        for excluded in ("indigo", "palette", "cloud answer", "favorite color?"):
            self.assertNotIn(excluded, request)
        self.assertIn("Handoff saved", out)

    def test_declined_replacement_and_local_clear(self):
        state, _, _ = self.run_chat(["/handoff original", "y", "/handoff replacement", "n",
            "/resume", "y", "continue", "exit"])
        self.assertIn("original", str(state["last_context"]))
        self.assertNotIn("replacement", str(state["last_context"]))
        state, _, _ = self.run_chat(["/resume", "y", "/clear", "continue", "exit"])
        self.assertNotIn("original", str(state["last_context"]))

    def test_corrected_handoff_survives_detour_but_not_second_switch(self):
        note = "Unsigned adder corrected to 8 bits. Carry test planned, not run."
        _, _, calls = self.run_chat([
            "Private prototype Raven uses 16 bits.", "Actually use 8 bits.",
            "/handoff " + note, "yes", "/provider codex", "yes",
            "/resume", "yes", "What happens at 255 + 1?", "why?",
            "Different topic. What is a solstice?", "Back to the adder. What's next?",
            "/provider ollama", "/provider codex", "yes", "why?", "exit"])
        requests = [json.loads(c.kwargs["prompt"].split("\n", 1)[1])
                    for c in calls if c.args[0] == "thread/sample"]
        self.assertEqual(len(requests), 5)
        self.assertNotIn("Raven", str(calls))
        self.assertNotIn("16 bits", str(calls))
        for request in requests[:4]:
            self.assertIn(note, request[0]["content"])
            self.assertEqual(str(request).count(note), 1)
        self.assertEqual([m["content"] for m in requests[1][1:]],
                         ["What happens at 255 + 1?", "cloud answer", "why?"])
        self.assertIn("solstice", str(requests[3]))
        self.assertEqual(requests[4], [{"role": "user", "content": "why?"}])

    def test_declining_new_note_preserves_only_previously_approved_context(self):
        _, _, calls = self.run_chat([
            "/handoff Approved adder", "y", "/provider codex", "y",
            "/resume", "y", "First question", "/handoff Private telescope", "y",
            "/resume", "n", "why?", "/clear", "/resume", "n", "continue", "exit"])
        prompts = [c.kwargs["prompt"] for c in calls if c.args[0] == "thread/sample"]
        self.assertNotIn("Private telescope", str(calls))
        self.assertEqual([p.count("Approved adder") for p in prompts], [1, 1, 0])
        self.assertNotIn("First question", prompts[-1])

    def test_explicit_reverse_handoff_keeps_subject_and_excludes_detour(self):
        note = "Kite simulator now uses an 8-bit adder. Carry test still pending."
        state, _, _ = self.run_chat([
            "/provider codex", "y", "Kite simulator uses a 16-bit adder.",
            "Actually make it 8 bits.", "Tell me about telescopes.",
            "/handoff " + note, "y", "/provider ollama", "/resume", "y", "why?", "exit"])
        request = state["last_context"][-1]["content"]
        self.assertIn(note, request)
        self.assertTrue(request.endswith("why?"))
        for excluded in ("16-bit", "telescopes", "cloud answer"):
            self.assertNotIn(excluded, str(state["last_context"]))

    def test_recent_turn_preview_can_omit_the_subject_of_a_correction(self):
        state, out, _ = self.run_chat([
            "/provider codex", "y", "The Kite simulator uses a 16-bit adder.",
            "Actually make it 8 bits.", "why?", "What next?", "/handoff", "y",
            "/provider ollama", "/resume", "y", "What next?", "exit"])
        preview = "Actually make it 8 bits.\nwhy?\nWhat next?"
        self.assertIn("Handoff preview: " + preview, out)
        self.assertIn(preview, state["last_context"][-1]["content"])
        self.assertNotIn("16-bit adder", str(state["last_context"]))

    def test_reapproved_correction_survives_history_trimming(self):
        with patch.object(config, "CODEX_HISTORY_PAIRS", 1):
            _, _, calls = self.run_chat([
                "/handoff Supply is 5 V", "y", "/provider codex", "y", "/resume", "y",
                "Correction. Supply is 9 V", "/handoff Supply is 9 V", "y", "/resume", "y",
                "What is a diode?", "Back to the supply. Which voltage?", "exit"])
        prompts = [c.kwargs["prompt"] for c in calls if c.args[0] == "thread/sample"]
        self.assertEqual(len(prompts), 3)
        self.assertIn("5 V", prompts[0])
        self.assertIn("9 V", prompts[-1])
        self.assertNotIn("5 V", prompts[-1])
        self.assertNotIn("Correction.", prompts[-1])

    def test_stale_note_pauses_before_sending_and_keeps_saved_copy(self):
        _, out, calls = self.run_chat([
            "/handoff Supply is 5 V", "y", "/provider codex", "y", "/resume", "y",
            "Correction. Supply is 9 V",
            *(f"detour {i}" for i in range(config.CODEX_HISTORY_PAIRS)),
            "Back to the supply. Which voltage?", "continue without note", "exit"])
        prompts = [c.kwargs["prompt"] for c in calls if c.args[0] == "thread/sample"]
        self.assertIn("9 V", prompts[-2])
        self.assertNotIn("Which voltage?", str(calls))
        self.assertIn("continue without note", prompts[-1])
        self.assertNotIn("5 V", prompts[-1])
        self.assertIn("Handoff unloaded", out)
        _, preview, _ = self.run_chat(["/resume", "n", "exit"])
        self.assertIn("Saved handoff: Supply is 5 V", preview)

    def test_declined_resume_does_not_extend_handoff(self):
        with patch.object(config, "CODEX_HISTORY_PAIRS", 1):
            _, out, calls = self.run_chat([
                "/handoff Old value", "y", "/provider codex", "y", "/resume", "y",
                "A correction", "/resume", "n", "detour", "blocked question", "exit"])
        self.assertIn("Handoff unloaded", out)
        self.assertNotIn("blocked question", str(calls))

    def test_byte_pressure_expires_note_before_pair_limit(self):
        with patch.object(config, "CODEX_DIALOGUE_BYTES", 600):
            _, out, calls = self.run_chat([
                "/handoff Original supply", "y", "/provider codex", "y", "/resume", "y",
                "Correction " + "x" * 200, "Long question " + "y" * 200, "exit"])
        self.assertIn("Handoff unloaded", out)
        self.assertIn("Correction", str(calls))
        self.assertNotIn("Long question", str(calls))

    def test_local_pause_then_refresh(self):
        # First three requests fit. The fourth needs to summarize the correction.
        with patch("wayne.memory.memory.select_window", side_effect=[0, 0, 0, 1, 1, 0]), \
                patch("wayne.memory.memory.update_summary", return_value="") as update:
            state, out, _ = self.run_chat([
                "/handoff Supply is 5 V", "y", "/resume", "y",
                "Correction. Supply is 9 V", "first detour", "second detour",
                "blocked question", "/handoff Supply is 9 V", "y", "/resume", "y",
                "Which voltage?", "exit"])
        self.assertEqual(update.call_count, 4)
        self.assertIn("Handoff unloaded", out)
        self.assertNotIn("blocked question", str(state["messages"]))
        self.assertNotIn("5 V", str(state["last_context"]))
        self.assertIn("9 V", state["last_context"][-1]["content"])

    def test_long_chat_resend_after_refresh_is_explicit_and_once(self):
        _, out, calls = self.run_chat([
            "/handoff Supply is 5 V", "y", "/provider codex", "y", "/resume", "y",
            "Correction. Supply is 9 V",
            *(f"detour {i}" for i in range(config.CODEX_HISTORY_PAIRS)),
            "Which voltage should I use?", "/retry", "/resend", "n",
            "/handoff Supply is 9 V", "y", "/resume", "y", "/resend", "y",
            "/resend", "exit"])
        prompts = [c.kwargs["prompt"] for c in calls if c.args[0] == "thread/sample"]
        self.assertEqual(len(prompts), config.CODEX_HISTORY_PAIRS + 2)
        self.assertIn("No ordinary request to retry", out)
        self.assertEqual(out.count("Held question: Which voltage"), 2)
        self.assertIn("No held question", out)
        self.assertIn("Which voltage", prompts[-1])
        self.assertNotIn("Which voltage", str(prompts[:-1]))
        self.assertIn("9 V", prompts[-1])
        self.assertNotIn("5 V", prompts[-1])

    def test_held_question_never_crosses_boundaries(self):
        for action in ("/clear", "/discard", "new subject", "/provider ollama"):
            with self.subTest(action=action), patch.object(config, "CODEX_HISTORY_PAIRS", 1):
                state, out, calls = self.run_chat([
                    "/handoff Old note", "y", "/provider codex", "y", "/resume", "y",
                    "correction", "detour", "unsent private question", action, "/resend", "exit"])
                self.assertIn("No held question", out)
                self.assertNotIn("unsent private question", str(calls))
                self.assertNotIn("unsent private question", str(state["messages"]))

    def test_local_held_question_rebuilt_without_note(self):
        with patch("wayne.memory.memory.select_window", side_effect=[0] * 15 + [1, 1, 1, 1]), \
                patch("wayne.memory.memory.update_summary", return_value=""):
            state, out, calls = self.run_chat([
                "/handoff Old note", "y", "/resume", "y",
                *(f"detour {i}" for i in range(15)), "What next?", "/resend", "y",
                "/resend", "exit"])
        self.assertIn("No active handoff", out)
        self.assertIn("No held question", out)
        self.assertEqual(state["last_context"][-1]["content"], "What next?")
        self.assertNotIn("Old note", str(state["last_context"]))
        self.assertFalse(calls)

    def test_local_held_question_cannot_reach_cloud_or_restart(self):
        with patch("wayne.memory.memory.select_window", side_effect=[0, 1, 1]), \
                patch("wayne.memory.memory.update_summary", return_value=""):
            _, out, calls = self.run_chat([
                "/handoff Local note", "y", "/resume", "y", "correction", "local secret",
                "/provider codex", "y", "/resend", "hello", "/provider ollama", "/resend", "exit"])
        self.assertEqual(out.count("No held question"), 2)
        self.assertNotIn("local secret", str(calls))
        _, out, _ = self.run_chat(["/resend", "exit"])
        self.assertIn("No held question", out)

    def test_bounded_dialogue_keeps_complete_pairs(self):
        with patch.object(config, "CODEX_HISTORY_PAIRS", 1):
            _, out, calls = self.run_chat(["/provider codex", "y", "old", "new", "latest", "exit"])
        prompts = [c.kwargs["prompt"] for c in calls if c.args[0] == "thread/sample"]
        items = json.loads(prompts[-1].split("\n", 1)[1])
        self.assertEqual([m["content"] for m in items], ["new", "cloud answer", "latest"])
        self.assertIn("Older exchanges omitted", out)

    def test_byte_limit_and_oversized_turn(self):
        pair = [dict(role="user", content="a"), dict(role="assistant", content="b")]
        limit = len(json.dumps(pair + [dict(role="user", content="🐢")],
                               ensure_ascii=False).encode())
        with patch.object(config, "CODEX_DIALOGUE_BYTES", limit):
            self.assertEqual(len(chat.bounded_request(pair, "🐢", None)), 3)
            self.assertEqual(len(chat.bounded_request(pair, "🐢!", None)), 1)
            _, out, calls = self.run_chat(["/provider codex", "y", "🐢" * limit, "ok", "exit"])
        self.assertIn("Nothing sent", out)
        self.assertEqual(sum(c.args[0] == "thread/sample" for c in calls), 1)

    def test_25_switch_cycles_never_mix_histories(self):
        lines = []
        for i in range(25):
            lines.extend([f"private local {i}", "/provider codex", "yes", f"cloud {i}",
                          "/provider ollama"])
        state, _, calls = self.run_chat([*lines, "exit"])
        prompts = [json.loads(c.kwargs["prompt"].split("\n", 1)[1])
                   for c in calls if c.args[0] == "thread/sample"]
        self.assertEqual(prompts, [[dict(role="user", content=f"cloud {i}")] for i in range(25)])
        self.assertEqual(len(state["messages"]), 1)

    def test_ctrl_c_at_switch_prompt_preserves_local_history(self):
        state, _, calls = self.run_chat(["private", "/provider codex", KeyboardInterrupt(), "exit"])
        self.assertEqual(state["messages"][1]["content"], "private")
        self.assertFalse(calls)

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
