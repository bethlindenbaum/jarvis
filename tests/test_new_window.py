from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import Mock, call, patch

from wayne.desktop import launcher


class NewWindowTests(TestCase):
    def test_ordinary(self):
        for text in ("Open Safari", "Open a Safari window", "launch safari window.", "/open Safari"):
            self.assertEqual(launcher.window_request(text), ("Safari", False))

    def test_explicit(self):
        for text in ("Open another Safari window", "open a new safari window!", "open new Safari window"):
            self.assertEqual(launcher.window_request(text), ("Safari", True))

    def test_reject_extra(self):
        for text in ("open Safari tab", "open a private Safari window", "open another Safari window and quit",
                     "open TextEdit file", "open 4 Safari windows", "open another Finder window",
                     "open a Safari window https://example.org", "open another Safari window\ny"):
            self.assertEqual(launcher.window_request(text), (None, False))

    def run_case(self, replies, name="Safari", explicit=False):
        helper = Mock()
        helper.call.side_effect = replies
        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")) as ask, redirect_stdout(StringIO()) as out:
            launcher.existing(helper, name, explicit)
        return helper, ask, out.getvalue()

    def test_explicit_no_prompt(self):
        for app in ("Safari", "TextEdit"):
            h, ask, out = self.run_case([dict(status="offer", count=2), dict(status="created", count=3)],
                                       app, True)
            ask.assert_not_called()
            self.assertIn("Verified one new", out)
            self.assertEqual(h.call.call_args_list, [call(dict(command="openAdditional", name=app)),
                                                    call(dict(command="create"))])

    def test_focus_existing(self):
        for app in ("Safari", "TextEdit"):
            h, ask, out = self.run_case([dict(status="preview"), dict(status="verified")], app)
            ask.assert_not_called()
            self.assertIn(f"{app} is in front", out)
            self.assertEqual(h.call.call_args_list, [call(dict(command="openExisting", name=app)),
                                                    call(dict(command="apply"))])

    def test_never_duplicate_on_ordinary_open(self):
        h, ask, _ = self.run_case([dict(status="offer", count=2), dict(status="cancelled")])
        ask.assert_not_called()
        self.assertEqual(h.call.call_args_list[-1], call(dict(command="cancel")))

    def test_focus_failure_does_not_create(self):
        h, ask, out = self.run_case([dict(status="preview"), dict(status="changed")])
        ask.assert_not_called()
        self.assertEqual(h.call.call_count, 2)
        self.assertNotIn("is in front", out)

    def test_empty(self):
        h, ask, out = self.run_case([dict(status="offer", count=0), dict(status="created", count=1)])
        ask.assert_not_called()
        self.assertIn("1 open", out)

    def test_calculator(self):
        for explicit in (True, False):
            h, ask, out = self.run_case([dict(status="preview"), dict(status="verified")],
                                       "Calculator", explicit)
            ask.assert_not_called()
            self.assertIn("already open", out)
            self.assertIn("in front", out)
            self.assertEqual(h.call.call_args_list[-1], call(dict(command="apply")))

    def test_already_front(self):
        h, _, out = self.run_case([dict(status="already")], "Calculator")
        h.call.assert_called_once()
        self.assertIn("Already in front", out)

    def test_changed(self):
        h, _, out = self.run_case([dict(status="offer", count=1), dict(status="changed")], explicit=True)
        self.assertIn("expired", out)
        self.assertEqual(h.call.call_count, 2)

    def test_no_retry(self):
        for response in (dict(status="created", count=4), dict(status="unverified"), TimeoutError()):
            h, _, out = self.run_case([dict(status="offer", count=1), response], explicit=True)
            self.assertEqual(h.call.call_count, 2)
            self.assertNotIn("Verified", out)

    def test_unavailable(self):
        for status in ("unknown", "access", "unavailable", "changed", "missing"):
            h, ask, _ = self.run_case([dict(status=status)], explicit=True)
            ask.assert_not_called()
            h.call.assert_called_once()

    def test_bad_count(self):
        h, ask, _ = self.run_case([dict(status="offer", count=False)], explicit=True)
        h.call.assert_called_once()
        ask.assert_not_called()

    def test_launcher_dispatch(self):
        switcher = Mock()
        switcher.call.side_effect = [dict(status="offer", count=1), dict(status="created", count=2)]
        with patch.object(launcher, "helper", return_value="running") as launch, \
                patch("builtins.input", side_effect=["Open a new Safari window", "exit"]), \
                redirect_stdout(StringIO()):
            launcher.interact(switcher)
        launch.assert_called_once_with("inspect", "Safari")
        self.assertEqual(switcher.call.call_count, 2)
