from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
import subprocess
from unittest import TestCase
from unittest.mock import call, patch

from wayne.actions.permissions import Decision
from wayne.desktop import launcher as app
from wayne.routing.modes import startup


class LauncherTests(TestCase):
    def setUp(self):
        self.helper = self.enterContext(patch.object(app, "helper", return_value="ready"))
        self.launcher = app.Launcher()

    def test_mode(self):
        self.assertEqual(startup(["--mode", "launch"], interactive=True), "launch")
        self.assertEqual(startup([], interactive=False), "local")

    def test_exact(self):
        for arg in ("Open Calculator", "launch calculator.", "/open Calculator!"):
            self.assertEqual(app.parse(arg), "Calculator")
        for arg in ("Open Calculator and Safari", "open /Applications/Safari.app",
                    "Open Safari https://example.com", "open Calculator; exit", "close Safari",
                    "open Terminal", "open calculator\ny", "open Safari --args"):
            self.assertIsNone(app.parse(arg))

    def test_not_ready(self):
        for status in ("starting", "running", "conflict", "missing", "unknown", "invalid"):
            self.helper.return_value = status
            self.assertIsInstance(self.launcher.propose("Safari"), str)
        self.assertEqual(self.helper.call_args_list, [call("inspect", "Safari")]*6)

    def test_decline(self):
        for decision in (True, "yes", None, Decision.DENY):
            plan = self.launcher.propose("TextEdit")
            self.assertIn("Cancelled", self.launcher.decide(plan, decision))
            self.assertIn("expired", self.launcher.decide(plan, Decision.APPROVE_ONCE))
        self.assertEqual(self.helper.call_count, 4)

    def test_forged(self):
        plan = self.launcher.propose("Calculator")
        for fake in (replace(plan), replace(plan, app="Safari")):
            self.assertIn("expired", self.launcher.decide(fake, Decision.APPROVE_ONCE))
        self.helper.assert_called_once()

    def test_replacement(self):
        first = self.launcher.propose("TextEdit")
        self.launcher.propose("Calculator")
        self.assertIn("expired", self.launcher.decide(first, Decision.APPROVE_ONCE))
        self.assertEqual(self.helper.call_count, 2)

    @patch.object(app, "monotonic", side_effect=[0, 60])
    def test_expired(self, clock):
        plan = self.launcher.propose("Safari")
        self.assertIn("expired", self.launcher.decide(plan, Decision.APPROVE_ONCE))
        self.helper.assert_called_once()

    def test_changed(self):
        for status in ("running", "missing", "starting", "conflict"):
            self.helper.side_effect = ["ready", status]
            plan = self.launcher.propose("Calculator")
            self.assertNotIn("Verified", self.launcher.decide(plan, Decision.APPROVE_ONCE))

    @patch.object(app, "sleep")
    def test_verify(self, pause):
        self.helper.side_effect = ["ready", "requested", "starting", "running"]
        plan = self.launcher.propose("Calculator")
        self.assertIn("Verified", self.launcher.decide(plan, Decision.APPROVE_ONCE))
        self.assertIn("expired", self.launcher.decide(plan, Decision.APPROVE_ONCE))
        self.assertEqual(self.helper.call_args_list, [
            call(method, "Calculator") for method in ("inspect", "launch", "inspect", "inspect")])

    @patch.object(app, "sleep")
    def test_no_launch_retry(self, pause):
        self.helper.side_effect = ["ready", "requested", "ready", "starting", "starting"]
        plan = self.launcher.propose("Safari")
        self.assertIn("No automatic retry", self.launcher.decide(plan, Decision.APPROVE_ONCE))
        self.assertEqual(self.helper.call_args_list.count(call("launch", "Safari")), 1)

    @patch("sys.stdin.isatty", return_value=False)
    def test_pipe(self, tty):
        with redirect_stdout(StringIO()), patch("builtins.input") as read:
            app.run()
        read.assert_not_called()
        self.helper.assert_not_called()

    @patch("sys.stdin.isatty", return_value=True)
    def test_cancel(self, tty):
        for cancel in ("", "no", "/stop", KeyboardInterrupt, EOFError):
            with redirect_stdout(StringIO()), patch("builtins.input", side_effect=["open Safari", cancel, "exit"]):
                app.run()
        self.assertEqual(self.helper.call_args_list, [call("inspect", "Safari")]*5)


@patch("sys.platform", "darwin")
@patch("subprocess.run")
class BoundaryTests(TestCase):
    def test_fixed_command(self, invoke):
        invoke.return_value.stdout = "ready\n"
        self.assertEqual(app.helper("inspect", "Calculator"), "ready")
        cmd, = invoke.call_args.args
        self.assertEqual(cmd[0], "/usr/bin/swift")
        self.assertTrue(cmd[1].endswith("/launch.swift"))
        self.assertEqual(cmd[2:], ["inspect", "Calculator"])
        self.assertNotIn("shell", invoke.call_args.kwargs)
        self.assertEqual(invoke.call_args.kwargs["stdin"], subprocess.DEVNULL)

    def test_unknown(self, invoke):
        for pair in (("launch", "Finder"), ("open", "Safari"), ("launch", "../Calculator")):
            with self.assertRaises(ValueError):
                app.helper(*pair)
        invoke.assert_not_called()

    def test_failure(self, invoke):
        for exc in (OSError(), subprocess.TimeoutExpired("swift", 30), subprocess.CalledProcessError(1,"swift")):
            invoke.side_effect = exc
            self.assertEqual(app.helper("launch", "Calculator"), "unverified")
