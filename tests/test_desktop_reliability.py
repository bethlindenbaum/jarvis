"""Exercise native plan guards without binding the fixture to any real window."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from wayne.desktop.focus import Focus


class TransportTests(TestCase):
    def test_helper_restarts_above_previous_ids(self):
        helper = Focus()
        with patch("sys.platform", "darwin"), patch("subprocess.Popen") as spawn, \
                patch("select.select", return_value=([1], [], [])):
            proc = spawn.return_value
            proc.stdout.readline.return_value = json.dumps(dict(status="listed", windows=[dict(id=27)]))
            helper.call(dict(command="list"))
            helper.close()
            proc.stdout.readline.return_value = '{"status":"changed"}'
            helper.call(dict(command="select", id=27))
            self.assertEqual(spawn.call_args.args[0][-1], "27")

    def test_corrupt_replies_stop_without_retry(self):
        for reply in ("", "null", "[]", "{}", '{"status":"listed","windows":[{"id":true}]}',
                      '{"status":"listed","windows":[{"id":2},{"id":2}]}'):
            f = Focus()
            f.process = proc = Mock()
            proc.stdout.readline.return_value = reply
            with patch("select.select", return_value=([1], [], [])), redirect_stdout(io.StringIO()), \
                    patch("builtins.input") as ask:
                f.handle(dict(command="list"))
            self.assertIsNone(f.process)
            proc.stdin.write.assert_called_once()
            ask.assert_not_called()

    def test_skipped_app(self):
        f = Focus()
        report = dict(status="listed", windows=[], skipped=1,
                      issues=[dict(name="Example\nApp", reason="Window listing unsupported")])
        with patch.object(f, "call", return_value=report), redirect_stdout(io.StringIO()) as out:
            f.handle(dict(command="list"))
        self.assertIn("Example App · Window listing unsupported", out.getvalue())

    def test_interrupted_approval_does_not_replay(self):
        for error in (BrokenPipeError, KeyboardInterrupt, TimeoutError):
            f = Focus()
            with patch.object(f, "call", side_effect=[dict(status="statePreview", action="minimize",
                    name="Fixture", geometry="A"), error]) as rpc, patch("builtins.input", return_value="yes"), \
                    redirect_stdout(io.StringIO()) as out:
                f.handle(dict(command="minimize", id=1))
            self.assertEqual(rpc.call_count, 2)
            self.assertIn("stopped", out.getvalue())


@skipUnless(sys.platform == "darwin", "Native Swift checks")
class NativeGuardTests(TestCase):
    def test_display_changes_expiry_and_history(self):
        src = (Path(__file__).resolve().parents[1] / "wayne/desktop/focus.swift").read_text()
        def section(start, end):
            return src[src.index(start):src.index(end, src.index(start))]
        # Use the production geometry, ready checks and history. Omit all AX writes.
        code = "import AppKit\n" + section("struct Display:", "func displays(")
        code += section("func destination(", "func eligible(")
        code += section("struct Layout {", "    func apply() -> Row") + "}\n"
        code += section("enum Inverse {", "var layout: Layout?")
        code += section("struct WindowStateChange {", "    func apply(undo:") + "}\n"
        code = code.replace("ProcessInfo.processInfo.systemUptime", "clockNow")
        code += (Path(__file__).parent / "desktop_guard_fixture.swift").read_text()
        with tempfile.TemporaryDirectory() as cache:
            subprocess.run(["/usr/bin/swift", "-module-cache-path", cache, "-"],
                           input=code, text=True, check=True, timeout=45)
