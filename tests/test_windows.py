import json
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from tests.test_inventory import MAIN, OTHER
from wayne.desktop import windows, inventory

ROW = dict(id=12, pid=77, app="Safari", x=-200, y=20, width=800, height=600,
           onscreen=True, hidden=False, frontApp=True)
DATA = dict(screens=[MAIN, OTHER], windows=[ROW, dict(ROW, id=15, x=-900)])


class WindowTests(TestCase):
    def setUp(self):
        self.snapshot = windows.Snapshot.parse(DATA)

    def location(self, **changes):
        return windows.Window.parse(dict(ROW, **changes)).displays(self.snapshot.screens)

    def test_same_app(self):
        self.assertEqual([w.id for w in self.snapshot.matching("sAfArI")], [12, 15])
        self.assertEqual(self.snapshot.matching("Notes"), ())

    def test_crossing(self):
        self.assertEqual(self.location(), "display 2, also 1")
        self.assertEqual(self.location(x=-600), "display 1, also 2")

    def test_tie(self):
        self.assertEqual(self.location(x=-400), "tie across displays 1, 2")

    def test_exact_edge(self):
        self.assertEqual(self.location(x=-800), "display 1")
        self.assertEqual(self.location(x=0), "display 2")

    def test_outside(self):
        self.assertEqual(self.location(y=-700), "outside known screens")
        self.assertEqual(self.snapshot.windows[0].displays(()), "outside known screens")

    def test_vertical(self):
        data = dict(DATA, screens=[MAIN, dict(OTHER, x=0, y=-900)])
        screens = windows.Snapshot.parse(data).screens
        self.assertEqual(windows.Window.parse(dict(ROW, x=0, y=-400)).displays(screens),
                         "display 1, also 2")

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            windows.Snapshot.parse(dict(DATA, windows=[ROW, ROW]))

    def test_malformed(self):
        for patch_data in (dict(id=True), dict(width=-1), dict(pid=0), dict(onscreen="false"),
                           dict(frontApp=1), dict(hidden=None), dict(app="")):
            with self.assertRaises(ValueError):
                windows.Window.parse(dict(ROW, **patch_data))

    def test_no_title(self):
        row = dict(ROW, title="Private material", app="Safari\n\x1b", onscreen=False)
        snapshot = windows.Snapshot.parse(dict(DATA, windows=[row]))
        with redirect_stdout(StringIO()) as out:
            windows.show(snapshot)
        self.assertNotIn("Private material", repr(snapshot) + out.getvalue())
        self.assertNotIn("\x1b", out.getvalue())
        self.assertIn("offscreen", out.getvalue())
        self.assertNotIn("focused", out.getvalue())

    def test_hidden(self):
        snapshot = windows.Snapshot.parse(dict(DATA, windows=[dict(ROW, hidden=True)]))
        with redirect_stdout(StringIO()) as out:
            windows.show(snapshot)
        self.assertIn("app hidden", out.getvalue())

    def test_empty(self):
        with redirect_stdout(StringIO()) as out:
            windows.show(self.snapshot, "unavailable")
        self.assertIn("still be running", out.getvalue())

    @patch("wayne.desktop.inventory.sys.platform", "darwin")
    @patch("subprocess.run")
    def test_fixed_command(self, invoke):
        invoke.return_value.stdout = json.dumps(DATA)
        self.assertEqual(windows.capture(), self.snapshot)
        cmd = invoke.call_args.args[0]
        self.assertEqual(cmd[0], "/usr/bin/swift")
        self.assertEqual(cmd[2:], ["--windows"])
        self.assertNotIn("shell", invoke.call_args.kwargs)

    def test_on_demand(self):
        with patch.object(inventory, "capture", return_value=inventory.Inventory(
                None, (), (), (), False, False)), patch.object(windows, "capture",
                return_value=self.snapshot) as capture, patch("wayne.brain.generate") as model, \
                patch("builtins.input", side_effect=["/show", "/windows safari", "/windows", "exit"]), \
                redirect_stdout(StringIO()) as out:
            inventory.run()
        self.assertEqual(capture.call_count, 2)
        self.assertEqual(out.getvalue().count("#12 Safari"), 2)
        model.assert_not_called()
