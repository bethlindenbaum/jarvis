import io
from contextlib import redirect_stdout
from unittest import TestCase
from unittest.mock import call, patch

from wayne.desktop import focus, launcher


class FocusTests(TestCase):
    def setUp(self):
        self.helper = focus.Focus()
        self.request = focus.request("focus Safari")
        self.preview = dict(status="preview", name="Safari", specific=False,
                            geometry="", minimized=False)

    def handle(self, response, answer="", result="cancelled"):
        with patch.object(self.helper, "call", side_effect=[response, {"status":result}]) as rpc, \
                patch("builtins.input", side_effect=[answer]) as read, redirect_stdout(io.StringIO()) as out:
            self.helper.handle(self.request)
        return rpc, read, out.getvalue()

    def test_commands(self):
        self.assertEqual(focus.request("Switch to Safari"), self.request)
        self.assertEqual(focus.request("/focus #12"), dict(command="select", id=12))
        self.assertEqual(focus.request("/windows Visual Studio Code"),
                         dict(command="list", name="Visual Studio Code"))
        self.assertEqual(focus.request("/back"), dict(command="back"))

    def test_malformed(self):
        for text in ("focus #0", "focus #-1", "focus #22 and launch", "focus ", "exit",
                     "open Safari", "focus A\nB", "focus #1.1"):
            self.assertIsNone(focus.request(text))

    def test_denial(self):
        for answer in ("", "no", "stop", "yes please", KeyboardInterrupt, EOFError):
            rpc, _, out = self.handle(self.preview, answer)
            self.assertEqual(rpc.call_args_list, [call(self.request), call(dict(command="cancel"))])
            self.assertIn("Cancelled", out)

    def test_approved(self):
        rpc, read, out = self.handle(self.preview, "Y", "verified")
        self.assertIn("app only", read.call_args.args[0])
        self.assertIn("Verified focus", out)
        self.assertEqual(rpc.call_args_list[-1], call(dict(command="apply")))

    def test_restore(self):
        row = dict(self.preview, specific=True, minimized=True, geometry="300 × 200 at (0, 0)")
        _, read, out = self.handle(row, "yes", "verified")
        self.assertIn("Restore and focus", read.call_args.args[0])
        self.assertIn("300 × 200", out)

    def test_stale(self):
        rpc, _, out = self.handle(self.preview, "yes", "changed")
        self.assertEqual(rpc.call_count, 2)
        self.assertNotIn("Verified", out)

    def test_unverified(self):
        rpc, _, out = self.handle(self.preview, "yes", "unverified")
        self.assertEqual(rpc.call_count, 2)
        self.assertIn("No automatic retry", out)

    def test_no_proposal(self):
        for status in ("access", "missing", "noPrevious", "ambiguous", "already", "changed", "unavailable"):
            rpc, read, out = self.handle(dict(status=status))
            read.assert_not_called()
            rpc.assert_called_once()
            self.assertIn(focus.MESSAGES[status], out)

    def test_no_windows(self):
        _, read, out = self.handle(dict(status="listed", windows=[]))
        self.assertIn("No standard windows", out)
        read.assert_not_called()

    def test_choices(self):
        rows = [dict(self.preview, id=i, focused=False, minimized=i == 1, geometry="test") for i in (1, 2)]
        rpc, read, out = self.handle(dict(status="listed", windows=rows))
        self.assertIn("#1 Safari", out)
        self.assertIn("#2 Safari", out)
        self.assertIn("minimized", out)
        rpc.assert_called_once()
        read.assert_not_called()

    def test_timeout(self):
        rpc, _, out = self.handle(TimeoutError())
        self.assertIn("stopped", out)
        rpc.assert_called_once()

    def test_terminal_isolated(self):
        with patch("sys.stdin.isatty", return_value=True), patch.object(focus.Focus, "handle") as handle, \
                patch.object(launcher, "helper") as launch, patch("builtins.input",
                side_effect=["focus Safari", "/back", "exit"]), redirect_stdout(io.StringIO()):
            launcher.run()
        self.assertEqual(handle.call_count, 2)
        launch.assert_not_called()
