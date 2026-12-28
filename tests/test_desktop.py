from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from wayne.actions.permissions import Decision
from wayne.brain import Reply
from wayne.desktop.planner import decode, suggest
from wayne.desktop.simulation import Action, Controller, INITIAL, Simulator, predict
from wayne.desktop.terminal import run
from wayne.routing.modes import startup

YES = Decision.APPROVE_ONCE
MOVE = Action("place", "Safari", "macbook", "left")


class DesktopTests(TestCase):
    def setUp(self):
        self.c = Controller()

    def approve(self, action):
        self.assertEqual(self.c.decide(self.c.propose(action), YES), "verified")
        return self.c.backend.observe()

    def test_layout(self):
        state = self.approve(MOVE)
        self.assertEqual(state.window("w1").rect, (0, 0, 720, 900))
        self.assertEqual(state.windows[1:], INITIAL.windows[1:])
        state = self.approve(Action("place", "w2", "external", "right"))
        self.assertEqual(state.window("w2").rect, (-960, 0, 960, 1080))

    def test_matrix(self):
        for w in INITIAL.windows:
            for d in INITIAL.displays:
                for layout in ("left", "right", "fill", "keep"):
                    with self.subTest(w=w.id, d=d.id, layout=layout):
                        result = predict(INITIAL, Action("place", w.id, d.id, layout))
                        x, y, width, height = result.window(w.id).rect
                        self.assertTrue(d.x <= x < x + width <= d.x + d.width)
                        self.assertTrue(0 <= y < y + height <= d.height)
                        self.assertEqual(result.active, INITIAL.active)

    def test_no_permission(self):
        for decision in (True, "yes", None, Decision.DENY):
            self.assertEqual(self.c.decide(self.c.propose(MOVE), decision), "declined")
        self.assertEqual(self.c.backend.observe(), INITIAL)

    def test_once(self):
        p = self.c.propose(MOVE)
        self.assertEqual(self.c.decide(p, YES), "verified")
        self.assertEqual(self.c.decide(p, YES), "expired")

    def test_replaced(self):
        first = self.c.propose(MOVE)
        self.c.propose(MOVE)
        self.assertEqual(self.c.decide(first, YES), "expired")

    def test_forged(self):
        p = self.c.propose(MOVE)
        self.assertEqual(self.c.decide(replace(p), YES), "expired")

    def test_stop(self):
        p = self.c.propose(MOVE)
        self.c.stop()
        self.assertEqual(self.c.decide(p, YES), "expired")

    def test_changed(self):
        for state in (replace(INITIAL, windows=INITIAL.windows[1:]),
                      replace(INITIAL, displays=INITIAL.displays[:1]),
                      replace(INITIAL, active="w3")):
            c = Controller()
            p = c.propose(MOVE)
            c.backend.apply(INITIAL, state)
            self.assertEqual(c.decide(p, YES), "changed")
            self.assertEqual(c.backend.observe(), state)

    def test_partial_failure(self):
        class Partial(Simulator):
            def apply(self, before, after):
                return super().apply(before, replace(after, active=None))
        c = Controller(Partial())
        self.assertEqual(c.decide(c.propose(MOVE), YES), "unverified")
        self.assertFalse(c.undo)

    def test_invalid(self):
        for a in (Action("delete", "Safari"), Action("open", "unknown"), Action("focus", "w99"),
                  Action("place", "w1", "absent", "keep"), Action("place", "w1", "macbook", "bad"),
                  Action("focus", "w1", "macbook"), Action("undo", "Safari")):
            with self.assertRaises(ValueError):
                self.c.propose(a)

    def test_ambiguous(self):
        other = replace(INITIAL.windows[0], id="w5")
        state = replace(INITIAL, windows=INITIAL.windows + (other,))
        with self.assertRaisesRegex(ValueError, "w1, w5"):
            predict(state, MOVE)
        self.assertEqual(predict(state, replace(MOVE, target="w1")).window("w5"), other)

    def test_undo(self):
        self.approve(MOVE)
        self.approve(Action("focus", "w1"))
        self.approve(Action("undo"))
        self.assertEqual(self.approve(Action("undo")), INITIAL)
        with self.assertRaises(ValueError):
            self.c.propose(Action("undo"))

    def test_preserve_opened_app(self):
        self.approve(MOVE)
        state = self.approve(Action("open", "TextEdit"))
        self.assertEqual(state.active, "w5")
        with self.assertRaises(ValueError):
            self.c.propose(Action("undo"))

    def test_open_focus(self):
        state = self.approve(Action("open", "Safari"))
        self.assertEqual(state.active, "w1")
        self.assertEqual(state.windows, INITIAL.windows)

    def test_minimize_restore(self):
        state = self.approve(Action("minimize", "w2"))
        self.assertIsNone(state.active)
        self.assertTrue(state.window("w2").minimized)
        state = self.approve(Action("restore", "w2"))
        self.assertFalse(state.window("w2").minimized)

    def test_structured_response(self):
        for raw in ('{}', 'null', '{"kind":"open","target":"Safari","approved":true}',
                    '{"kind":"open","kind":"focus","target":"Safari"}',
                    '{"kind":"close","target":"Safari"}', '{"kind":"undo"}',
                    '{"kind":"focus","target":["w1"]}', 'not JSON'):
            with self.assertRaises(ValueError):
                decode(Reply(raw, (0, 0), False))

    def test_local_only(self):
        answer = Reply('{"kind":"focus","target":"w1"}', (1, 1), False)
        with patch("wayne.desktop.planner.brain.generate", return_value=answer) as generate:
            self.assertEqual(suggest("Show the browser", INITIAL), Action("focus", "w1"))
            self.assertEqual(generate.call_args.kwargs["purpose"], "proposal")
        with self.assertRaises(ValueError):
            decode(replace(answer, truncated=True))

    def test_terminal(self):
        self.assertEqual(startup(["--mode", "desktop"], interactive=True), "desktop")
        with redirect_stdout(StringIO()) as out, patch("builtins.input", side_effect=[
                "/focus w1", "", "/focus w1", KeyboardInterrupt, "/focus w1", "y",
                "/undo", "y", "exit"]), patch("wayne.desktop.terminal.suggest") as model:
            run()
        model.assert_not_called()
        self.assertIn("declined", out.getvalue())
        self.assertIn("stopped", out.getvalue())
        self.assertEqual(out.getvalue().count("Simulation verified."), 2)

    def test_move_does_not_grant_resize(self):
        answer = Reply('{"kind":"place","target":"Safari","display":"macbook","layout":"left"}',
                       (0, 0), False)
        with patch("wayne.desktop.planner.brain.generate", return_value=answer):
            self.assertEqual(suggest("Move Safari to my laptop", INITIAL).layout, "keep")
            with self.assertRaises(ValueError):
                suggest("Move Safari", INITIAL)
            with self.assertRaises(ValueError):
                suggest("Move a window to the MacBook", INITIAL)

    def test_mixed(self):
        with patch("wayne.desktop.planner.brain.generate") as generate:
            with self.assertRaises(ValueError):
                suggest("Open Calculator and minimize Terminal", INITIAL)
            generate.assert_not_called()
