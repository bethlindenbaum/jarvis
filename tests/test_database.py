import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.enterContext(patch("wayne.memory.session_summary.save_session"))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.db_path = root / "data" / "wayne.db"
        relative = Path("wayne/memory/database.py")
        (root / relative.parent).mkdir(parents=True)
        self.script = shutil.copy(Path(__file__).resolve().parents[1] / relative, root / relative)
        self.cli("--save", "test", "color", "blue")
        self.cli("--save", "other", "color", "red")

    def cli(self, *args, answer="", status=0):
        result = subprocess.run([sys.executable, self.script, *args], input=answer,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout

    def test_update_and_delete_one_memory(self):
        self.cli("--update", "test", "color", "Beth's green")
        self.assertIn("[1] test / color = Beth's green", self.cli("--list"))
        self.cli("--delete", "test", "color", answer="yes\n")
        listing = self.cli("--list")
        self.assertNotIn("test / color", listing)
        self.assertIn("other / color = red", listing)

    def test_no_unintended_changes(self):
        before = self.cli("--list")
        self.cli("--delete", "test", "color", answer="no\n")
        self.cli("--delete", "test", "color")
        self.cli("--update", "test", "color", " ", status=2)
        self.assertIn("not found", self.cli("--update", "test", "missing", "new"))
        self.assertIn("not found", self.cli("--delete", "test", "missing"))
        self.assertEqual(before, self.cli("--list"))

    def test_chat_inspection_is_local_and_survives_clear(self):
        import io
        import runpy
        from contextlib import redirect_stdout
        from unittest.mock import patch

        path = self.db_path
        before = path.read_bytes()
        commands = ["/memories", "/clear", "/MEMORIES", "/history", "exit"]
        output = io.StringIO()
        with patch("wayne.memory.database.DATABASE_PATH", path), patch("wayne.brain.generate") as generate, \
                patch("builtins.input", side_effect=commands), redirect_stdout(output):
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        generate.assert_not_called()
        self.assertEqual(output.getvalue().count("test / color = blue"), 2)
        self.assertEqual(len(state["messages"]), 1)
        self.assertEqual(before, path.read_bytes())

    def test_saved_context_across_chat_sessions(self):
        import io
        import runpy
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from wayne.brain import Reply

        path = self.db_path
        self.cli("--save", "preference", "favorite_color", "navy")
        self.cli("--save", "preference", "favorite_number", "1739")
        self.cli("--save", "project", "current_project", "Finch")
        before = path.read_bytes()
        question = "What's my favorite color?"
        output = io.StringIO()
        with patch("wayne.memory.database.DATABASE_PATH", path), redirect_stdout(output), \
                patch("wayne.brain.generate", return_value=Reply("OK", (40, 2), False)) as model:
            for lines in ([question, "My favorite color is green", "no", question, "/clear", question],
                          [question, "/clear", "What's my current project?", "Explain CPUs"]):
                with patch("builtins.input", side_effect=[*lines, "exit"]):
                    state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        self.assertEqual(output.getvalue().count("Wayne: navy"), 4)
        self.assertNotIn("Wayne: green", output.getvalue())
        self.assertEqual(model.call_count, 3)
        self.assertIn("Finch", str(model.call_args_list[1]))
        self.assertNotIn("1739", str(model.call_args_list))
        self.assertNotIn("Finch", str(model.call_args))
        self.assertNotIn("Saved facts", str(state["messages"]))
        self.assertEqual(before, path.read_bytes())

    def test_ownership_after_clear_and_correction(self):
        import io
        import runpy
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from wayne.brain import Reply
        from personality import USER_NAME

        path = self.db_path
        self.cli("--save", "preference", "favorite_color", "blue")
        lines = ["What's my favorite color?", "/clear", "what is my favorite color",
                 "WHAT’S MY FAVOURITE COLOUR ?", "who's favorite color is blue",
                 "Whose favorite color is red?", "My favorite color is green.", "yes",
                 "Whose favorite color is blue?", "Whose favorite color is green?",
                 "What's your favorite color?", "exit"]
        with patch("wayne.memory.database.DATABASE_PATH", path), redirect_stdout(io.StringIO()), \
                patch("builtins.input", side_effect=lines), \
                patch("wayne.brain.generate", return_value=Reply("OK", (40, 2), False)) as model:
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        replies = [m["content"] for m in state["messages"] if m["role"] == "assistant"]
        self.assertEqual(replies[:3], ["blue", "blue", USER_NAME])
        self.assertIn("can't verify", replies[3])
        self.assertIn("can't verify", replies[5])
        self.assertEqual(replies[6], USER_NAME)
        self.assertEqual(model.call_count, 2)
        self.assertIn("no established personal favorites", model.call_args.args[0][-1]["content"])
        self.assertEqual(state["preferences"].facts, {"color": "green"})

    def test_project_phrasing_and_ownership(self):
        from unittest.mock import patch
        from wayne.memory.saved_context import retrieve
        self.enterContext(patch("wayne.memory.saved_context.select_memory", return_value=None))

        path = self.db_path
        self.cli("--save", "project", "current_project", "Building Wayne")
        self.cli("--save", "preference", "favorite_number", "1739")
        with patch("wayne.memory.database.DATABASE_PATH", path):
            for question in [
                "what project am i working on", "Which project am I currently working on?",
                "What am I working on?", "What's my current project?", "What's my project?",
                "Remind me what project I’m working on.", "Do you know what I am working on?",
            ]:
                with self.subTest(question=question):
                    _, notes = retrieve(question, None, {})
                    self.assertIn("Building Wayne", notes)
                    self.assertNotIn("1739", notes)
            for question in [
                "What project are you working on?", "What's your current project?",
                "What project is she working on?", "What project should I start?",
                "How do I fix my projector?", "Explain CPUs",
            ]:
                with self.subTest(question=question):
                    self.assertEqual(retrieve(question, None, {}), (None, ""))

    def test_automatic_memory_across_restarts(self):
        import io
        import runpy
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from wayne.brain import ModelError, Reply

        path = self.db_path
        output = io.StringIO()
        reply = Reply("My favorite number is 999.", (30, 8), False)
        with patch("wayne.memory.database.DATABASE_PATH", path), redirect_stdout(output), \
                patch("wayne.brain.generate", return_value=reply) as model:
            def session(*lines):
                with patch("builtins.input", side_effect=[*lines, "exit"]):
                    runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
            session("My favourite colour is deep blue.", "My project is called Finch.",
                    "My favorite color is green.", "no", "What's my favorite color?")
            session("What's my favorite color?", "What project am I working on?")
            self.assertIn("Finch", model.call_args.args[0][-1]["content"])
            model.side_effect = ModelError("offline")
            session("My favorite fruit is mango.")
        self.assertNotIn("Wayne: green", output.getvalue())
        self.assertIn("Wayne: deep blue", output.getvalue())
        self.assertIn("Persistent memory unchanged", output.getvalue())
        listing = self.cli("--list")
        self.assertIn("favorite_color = deep blue", listing)
        self.assertIn("current_project = Finch", listing)
        self.assertNotIn("mango", listing)
        self.assertNotIn("999", listing)

    def test_only_explicit_statements_are_candidates(self):
        from wayne.memory.preferences import explicit_memory
        for text in ["My favorite color is blue?", "My favorite color is probably blue",
                     "My favorite color is blue I think", "My favorite color is not blue",
                     "Your favorite color is blue", "It's blue", "My favorite password is abc",
                     "My project is Falcon. Don't remember that.", "My project is maybe Finch",
                     'You said "My favorite number is 19"', "My favorite number is 17 or 18"]:
            with self.subTest(text=text):
                self.assertIsNone(explicit_memory(text))
        self.assertEqual(explicit_memory("My favorite number is 17"),
                         ("preference", "favorite_number", "17"))

    def test_explicit_corrections_persist_without_prompt(self):
        import io
        import runpy
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from wayne.brain import Reply

        path = self.db_path
        self.cli("--save", "preference", "favorite_animal", "a dog")
        self.cli("--save", "project", "current_project", "Finch")
        output = io.StringIO()
        with patch("wayne.memory.database.DATABASE_PATH", path), redirect_stdout(output), \
                patch("wayne.brain.generate", return_value=Reply("OK", (40, 2), False)):
            for lines in [
                ["Actually, my favorite animal is a wolf.", "My current project is now Kite.",
                 "Correction: my favorite animal is probably a cat.", "exit"],
                ["What's my favorite animal?", "exit"],
            ]:
                with patch("builtins.input", side_effect=lines):
                    runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        self.assertIn("Wayne: a wolf", output.getvalue())
        listing = self.cli("--list")
        self.assertIn("[3] preference / favorite_animal = a wolf", listing)
        self.assertIn("[4] project / current_project = Kite", listing)

    def test_competing_edit_while_confirming(self):
        from wayne.memory import database
        from unittest.mock import patch

        def confirm(*args):
            self.cli("--update", "test", "color", "purple")
            return True

        with patch("wayne.memory.database.DATABASE_PATH", self.db_path):
            self.assertFalse(database.remember_new("test", "color", "green",
                                                   correction=False, confirm=confirm))
        self.assertIn("test / color = purple", self.cli("--list"))

    def test_contextual_corrections_survive_restart(self):
        import io
        import runpy
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from wayne.brain import Reply

        path = self.db_path
        self.cli("--save", "preference", "favorite_animal", "a dog")
        question = "What is my favorite animal?"
        with patch("wayne.memory.database.DATABASE_PATH", path), redirect_stdout(io.StringIO()), \
                patch("wayne.brain.generate", return_value=Reply("OK", (40, 2), False)):
            def session(*lines):
                with patch("builtins.input", side_effect=[*lines, "exit"]):
                    state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
                return [m["content"] for m in state["messages"] if m["role"] == "assistant"]

            replies = session(question, "actually i think it is a turtle", question,
                              "my favorite animal is a turtle", "y", question,
                              "actually no it is a dog", question)
            # Tentative remarks are handled locally, outside the summary input.
            self.assertEqual(replies, ["a dog", "a dog", "OK", "a turtle", "OK", "a dog"])
            self.assertEqual(session(question), ["a dog"])
            for phrase, value in [("Actually, no, it’s a wolf.", "a wolf"),
                                  ("Wait, it's a dog.", "a dog"),
                                  ("No, I meant a turtle.", "a turtle"),
                                  ("I've changed my mind. It's a dog.", "a dog")]:
                session(question, phrase)
                self.assertEqual(session(question), [value])
            for phrase in ["Actually, it's probably a wolf.", "Wait, it's a cat?",
                           "Actually, no, it's a cat or a dog."]:
                self.assertEqual(session(question, phrase, question)[-1], "a dog")
            session(question, "Explain CPUs", "No, I meant a fox.")
            session(question, "/clear", "Wait, it's a fox.")
            self.assertEqual(session(question), ["a dog"])

    def test_commands_and_tentative_preferences_stay_local(self):
        import io
        import runpy
        from contextlib import redirect_stdout
        from unittest.mock import patch

        path = self.db_path
        self.cli("--save", "preference", "favorite_animal", "a turtle")
        before = path.read_bytes()
        lines = ["/memory", "/mistyped", "Can you remember my favorite animal after I restart?", "actually i think my favorite animal is a dog",
                 "/memories", "what is my favorite animal", "actually I think it is a dog",
                 "what is my favorite animal", "exit"]
        output = io.StringIO()
        with patch("wayne.memory.database.DATABASE_PATH", path), redirect_stdout(output), \
                patch("builtins.input", side_effect=lines), patch("wayne.brain.generate") as model:
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        model.assert_not_called()
        self.assertEqual(output.getvalue().count("favorite_animal = a turtle"), 2)
        self.assertIn("Unknown command", output.getvalue())
        self.assertIn("survive restarts", output.getvalue())
        self.assertEqual(output.getvalue().count("Wayne: a turtle"), 2)
        self.assertEqual(output.getvalue().count("saved memories unchanged"), 2)
        self.assertNotIn("a dog", str(state["messages"]))
        self.assertEqual(before, path.read_bytes())

    def test_unverified_status_does_not_enter_history(self):
        import io
        import runpy
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from wayne.brain import Reply

        path = self.db_path
        lines = ["remember this", "My favorite animal is a dog", "exit"]
        output = io.StringIO()
        with patch("wayne.memory.database.DATABASE_PATH", path), redirect_stdout(output), \
                patch("builtins.input", side_effect=lines), \
                patch("wayne.brain.generate", side_effect=[
                    Reply('Got it—updated: {"preference.favorite_animal":"a dog"}', (40, 12), False),
                    Reply("I've deleted your memories.", (40, 10), False)]):
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        self.assertIn("Saved memory: preference / favorite_animal = a dog", output.getvalue())
        self.assertIn("I didn't change any saved memories", output.getvalue())
        self.assertNotRegex(output.getvalue() + str(state["messages"]), "Got it—updated|I've deleted")
