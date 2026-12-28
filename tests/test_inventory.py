from contextlib import redirect_stdout
from io import StringIO
import json
import subprocess
from unittest import TestCase
from unittest.mock import patch

from wayne.desktop.inventory import Inventory, InventoryError, Screen, capture, run, show
from wayne.routing.modes import startup

MAIN = dict(name="Built-in", primary=True, builtin=True, width=1440, height=900,
            x=0, y=0, pixels=[2880, 1800])
OTHER = dict(MAIN, name="Monitor", primary=False, builtin=False, x=-1920, width=1920)
DATA = dict(active="Safari", running=["Safari", "Calculator"], installed=["Notes", "Safari"],
            partial=False, accessibility=False, screens=[MAIN, OTHER])


class InventoryTests(TestCase):
    def test_entry(self):
        self.assertEqual(startup(["--mode", "inventory"], interactive=True), "inventory")
        self.assertEqual(startup([], interactive=False), "local")

    def test_left(self):
        screen, main = Inventory.parse(DATA).screens
        self.assertEqual(screen.relative(main), "left of primary")
        self.assertEqual(main.relative(main), "primary")
        self.assertEqual(main.pixels, (2880, 1800))

    def test_relative(self):
        for x, y, label in [(1440, 0, "right of primary"), (0, -900, "above primary"),
                            (0, 900, "below primary"), (0, 0, "overlaps primary")]:
            screen = Screen.parse(dict(OTHER, x=x, y=y))
            self.assertEqual(screen.relative(Screen.parse(MAIN)), label)

    def test_no_primary(self):
        self.assertEqual(Screen.parse(OTHER).relative(None), "position unknown")

    def test_single(self):
        with redirect_stdout(StringIO()) as out:
            show(Inventory.parse(dict(DATA, screens=[MAIN])), "/show")
        self.assertNotIn("external", out.getvalue())
        self.assertIn("1440 × 900 points", out.getvalue())
        self.assertIn("2880 × 1800", out.getvalue())

    def test_missing(self):
        with redirect_stdout(StringIO()) as out:
            show(Inventory.parse(dict(DATA, screens=[], active=None, partial=True)), "/show")
        self.assertIn("unavailable", out.getvalue())
        self.assertIn("could not be scanned", out.getvalue())
        self.assertIn("No display", out.getvalue())

    def test_filter(self):
        with redirect_stdout(StringIO()) as out:
            show(Inventory.parse(DATA), "/apps saf")
        self.assertEqual(out.getvalue(), "Safari\n")

    def test_malformed(self):
        for change in (dict(screens="bad"), dict(running=1), dict(installed=[False]),
                       dict(accessibility="false"), dict(screens=[dict(MAIN, height=0)]),
                       dict(screens=[dict(MAIN, pixels=[1])]), dict(screens=[dict(MAIN, x=True)])):
            with self.assertRaises(ValueError):
                Inventory.parse(dict(DATA, **change))

    def test_control_characters(self):
        result = Inventory.parse(dict(DATA, active="App\n\x1b[31m"))
        self.assertNotIn("\n", result.active)
        self.assertNotIn("\x1b", result.active)

    @patch("wayne.desktop.inventory.sys.platform", "darwin")
    @patch("wayne.desktop.inventory.subprocess.run")
    def test_fixed_invocation(self, invoke):
        invoke.return_value.stdout = json.dumps(DATA)
        self.assertEqual(capture(), Inventory.parse(DATA))
        cmd, = invoke.call_args.args
        self.assertEqual(cmd[0], "/usr/bin/swift")
        self.assertTrue(cmd[1].endswith("/inventory.swift"))
        self.assertEqual(len(cmd), 2)
        self.assertNotIn("shell", invoke.call_args.kwargs)

    @patch("wayne.desktop.inventory.sys.platform", "darwin")
    @patch("wayne.desktop.inventory.subprocess.run")
    def test_errors(self, invoke):
        for failure in (OSError("private details"), subprocess.TimeoutExpired("test", 1),
                        subprocess.CalledProcessError(1, "private details")):
            invoke.side_effect = failure
            with self.assertRaises(InventoryError) as error:
                capture()
            self.assertNotIn("private details", str(error.exception))

    @patch("wayne.desktop.inventory.sys.platform", "linux")
    @patch("wayne.desktop.inventory.subprocess.run")
    def test_other_platform(self, invoke):
        with self.assertRaises(InventoryError):
            capture()
        invoke.assert_not_called()

    def test_refresh_and_no_actions(self):
        with patch("wayne.desktop.inventory.capture", side_effect=[
                Inventory.parse(DATA), InventoryError("timeout")]) as probe, \
                patch("builtins.input", side_effect=["/open Safari", "/access", "/refresh", "/active", "exit"]), \
                patch("wayne.brain.generate") as generate, redirect_stdout(StringIO()) as out:
            run()
        self.assertEqual(probe.call_count, 2)
        generate.assert_not_called()
        self.assertIn("No current snapshot", out.getvalue())
        self.assertEqual(out.getvalue().count("Safari"), 1)
