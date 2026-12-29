from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import call, patch

from wayne.desktop import focus, launcher


class WindowStateTests(TestCase):
    def test_commands(self):
        for action in ("minimize", "restore", "maximize"):
            for prefix in ("/", "", "Wayne, please "):
                data = focus.request(prefix + action + " #23")
                self.assertEqual(data["id"], 23)
                if action == "maximize":
                    self.assertEqual(data, dict(command="place", id=23, display="current", mode="fill"))
                else:
                    self.assertEqual(data["command"], action)
        self.assertEqual(focus.request("Could you minimize the Safari window?"),
                         dict(command="minimize", name="Safari"))
        self.assertEqual(focus.request("Restore VS Code"), dict(command="restore", name="Visual Studio Code"))
        self.assertEqual(focus.request("Maximize Safari on my laptop")["display"], "macbook")

    def test_bad_input(self):
        for text in ("minimize #0", "restore #-1", "maximize #1 and quit", "restore #2\ny",
                     "minimize all Safari windows", "minimize Safari and delete Mail"):
            self.assertIsNone(focus.request(text))

    def invoke(self, action, answer, result, status="statePreview"):
        helper = focus.Focus()
        responses = [dict(status=status, name="Safari", geometry="500 × 600", action=action),
                     dict(status=result)]
        with patch.object(helper, "call", side_effect=responses) as rpc, \
                patch("builtins.input", side_effect=[answer]) as ask, redirect_stdout(StringIO()) as out:
            helper.handle(dict(command=action, id=1))
        return rpc.call_args_list, ask, out.getvalue()

    def test_approval(self):
        for action in ("minimize", "restore"):
            calls, _, out = self.invoke(action, "Yes", action + "d")
            self.assertEqual(calls, [call(dict(command=action, id=1)), call(dict(command="applyState"))])
            self.assertIn("Verified", out)

    def test_cancel(self):
        for answer in ("", "yes please", "n", EOFError, KeyboardInterrupt):
            calls, _, out = self.invoke("minimize", answer, "cancelled")
            self.assertEqual(calls[-1], call(dict(command="cancel")))
            self.assertIn("Cancelled", out)

    def test_no_op(self):
        for status in ("alreadyRestored", "alreadyMinimized", "changed", "stateUnsupported", "preview"):
            calls, ask, out = self.invoke("restore", "y", "", status)
            self.assertEqual(len(calls), 1)
            ask.assert_not_called()
            self.assertNotIn("Verified", out)

    def test_no_retry(self):
        for result in ("changed", "stateUnknown", "restored"):
            calls, _, out = self.invoke("minimize", "y", result)
            self.assertEqual(len(calls), 2)
            self.assertNotIn("Verified", out)

    def test_multi_window(self):
        helper = focus.Focus()
        rows = [dict(id=i, name="Safari", minimized=False, focused=False, geometry="500 × 600")
                for i in (1, 2)]
        responses = [dict(status="listed", windows=rows),
                     dict(status="statePreview", action="minimize", name="Safari", geometry="500 × 600"),
                     dict(status="cancelled")]
        with patch.object(helper, "call", side_effect=responses) as rpc, redirect_stdout(StringIO()), \
                patch("builtins.input", side_effect=["minimize Safari", "2", "n", "exit"]), \
                patch.object(launcher.interpret, "suggest") as model:
            launcher.interact(helper)
        model.assert_not_called()
        self.assertEqual(rpc.call_args_list, [call(dict(command="list", name="Safari")),
                         call(dict(command="minimize", id=2)), call(dict(command="cancel"))])

    def test_global_list(self):
        self.assertEqual(focus.request("/windows"), dict(command="list"))
        self.assertEqual(focus.request("/windows Safari"), dict(command="list", name="Safari"))
        helper = focus.Focus()
        with patch.object(helper, "call", return_value=dict(status="listed", skipped=1, windows=[])), \
                patch("builtins.input") as ask, redirect_stdout(StringIO()) as out:
            helper.handle(focus.request("/windows"))
        ask.assert_not_called()
        self.assertIn("Could not inspect 1", out.getvalue())

    def test_combined_restore_fill(self):
        for answer, expected in (("yes", "applyLayout"), ("", "cancel"), (KeyboardInterrupt, "cancel")):
            helper = focus.Focus()
            responses = [dict(status="listed", windows=[dict(id=1)]),
                         dict(status="layoutPreview", restoreFirst=True, name="Safari",
                              before="A", after="B", destination="MacBook"),
                         dict(status="placed", geometry="B") if expected == "applyLayout" else dict(status="cancelled")]
            with patch.object(helper, "call", side_effect=responses) as rpc, \
                    patch("builtins.input", side_effect=[answer]) as ask, redirect_stdout(StringIO()) as out:
                helper.handle(focus.request("/maximize Safari"))
            ask.assert_called_once()
            self.assertIn("Restore and maximize #1", out.getvalue())
            self.assertEqual(rpc.call_args_list, [call(dict(command="list", name="Safari")),
                             call(dict(command="place", id=1, display="current", mode="fill")),
                             call(dict(command=expected))])

    def test_restore_only_reported(self):
        helper = focus.Focus()
        replies = [dict(status="layoutPreview", restoreFirst=True, name="Safari", before="A", after="B"),
                   dict(status="restoreOnly")]
        with patch.object(helper, "call", side_effect=replies) as rpc, \
                patch("builtins.input", return_value="y"), redirect_stdout(StringIO()) as out:
            helper.handle(focus.request("/maximize #1"))
        self.assertIn("maximize stopped", out.getvalue())
        self.assertNotIn("Verified", out.getvalue())
        self.assertEqual(rpc.call_count, 2)

    def test_state_undo_confirmation(self):
        for action in ("minimize", "restore"):
            for answer in ("y", "", KeyboardInterrupt, EOFError):
                helper = focus.Focus()
                replies = [dict(status="undoStatePreview", action=action, name="Safari", geometry="A"),
                           dict(status=action + "d" if answer == "y" else "cancelled")]
                with patch.object(helper, "call", side_effect=replies) as rpc, \
                        patch("builtins.input", side_effect=[answer]) as ask, redirect_stdout(StringIO()) as out:
                    helper.handle(focus.request("/undo"))
                ask.assert_called_once()
                self.assertIn("Undo → " + action, out.getvalue())
                self.assertEqual(rpc.call_args_list[-1], call(dict(command="applyState" if answer == "y" else "cancel")))
                self.assertEqual("Verified" in out.getvalue(), answer == "y")

    def test_combined_undo_confirmation(self):
        helper = focus.Focus()
        replies = [dict(status="layoutPreview", minimizeLast=True, name="Safari", before="A", after="B"),
                   dict(status="minimized")]
        with patch.object(helper, "call", side_effect=replies) as rpc, \
                patch("builtins.input", return_value="yes") as ask, redirect_stdout(StringIO()) as out:
            helper.handle(focus.request("/undo"))
        ask.assert_called_once()
        self.assertIn("then minimize", out.getvalue())
        self.assertIn("Verified original frame", out.getvalue())
        self.assertEqual(rpc.call_args_list[-1], call(dict(command="applyLayout")))

    def test_stale_undo_does_not_prompt(self):
        helper = focus.Focus()
        with patch.object(helper, "call", return_value=dict(status="undoChanged")) as rpc, \
                patch("builtins.input") as ask, redirect_stdout(StringIO()) as out:
            helper.handle(focus.request("/undo"))
        ask.assert_not_called()
        rpc.assert_called_once()
        self.assertIn("preserve", out.getvalue())
