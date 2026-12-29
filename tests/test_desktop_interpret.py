import json
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch, call

from wayne import brain
from wayne.desktop import interpret, launcher, focus


TEXT = "Could you slide Safari over to my other monitor?"
PLAN = dict(kind="place", target="Safari", display="other", layout="keep")


def reply(**changes):
    return brain.Reply(json.dumps({**PLAN, **changes}), (None, None), False)


@patch("wayne.desktop.interpret.brain.generate")
class InterpretationTests(TestCase):
    def test_minimal_local_context(self, generate):
        generate.return_value = reply()
        self.assertEqual(interpret.suggest(TEXT), dict(command="place", name="Safari",
                                                      display="other", mode="keep"))
        args, kwargs = generate.call_args
        self.assertEqual(kwargs["purpose"], "proposal")
        self.assertTrue(kwargs["structured"])
        self.assertEqual(len(args[0]), 2)
        self.assertEqual(args[0][1], dict(role="user", content=TEXT))
        self.assertNotIn("TextEdit", args[0][0]["content"])

    def test_invalid_model_output(self, generate):
        for item in (reply(kind="open"), reply(kind="applyLayout"), reply(approved="yes"),
                     reply(target="Mail"), reply(target="Safa"), reply(target="#1"),
                     reply(display="external"), reply(layout="fill"), reply(layout="left"),
                     brain.Reply("{}", (0, 0), True), brain.Reply("bad", (0, 0), False),
                     brain.Reply('{"kind":"place","kind":"place"}', (0, 0), False)):
            generate.return_value = item
            with self.assertRaises(ValueError):
                interpret.suggest(TEXT)

    def test_preflight(self, generate):
        for text in ("", "/stop", "/place #1 external bogus", "Hello", "Move it somewhere",
                     "Close Safari on the laptop", TEXT + "\ny", "external " + "a"*520,
                     "Move Safari to my laptop and delete it", "other monitor or external screen"):
            try:
                self.assertIsNone(interpret.suggest(text))
            except ValueError:
                pass
        generate.assert_not_called()

    def test_preserve_existing_position(self, generate):
        for text in ("Leave Safari on my laptop", "Safari should stay on my external monitor",
                     "Keep Safari unchanged on my laptop"):
            with self.assertRaises(ValueError):
                interpret.suggest(text)
        generate.assert_not_called()

    def test_window_number(self, generate):
        generate.return_value = reply(target="#2")
        self.assertEqual(interpret.suggest("Slide #2 to the other screen")["id"], 2)
        for text in ("Slide #23 to the other screen", "Slide #2 #3 to the other screen"):
            with self.assertRaises(ValueError):
                interpret.suggest(text)

    def test_local_only_and_cancel(self, generate):
        helper = focus.Focus()
        generate.return_value = reply()
        replies = [dict(status="listed", windows=[dict(id=8)]),
                   dict(status="layoutPreview", name="Safari", before="A", after="B"),
                   dict(status="cancelled")]
        with patch.object(helper, "call", side_effect=replies) as rpc, redirect_stdout(StringIO()), \
                patch("builtins.input", side_effect=[TEXT, "", "exit"]):
            launcher.interact(helper)
        self.assertEqual(rpc.call_args_list, [call(dict(command="list", name="Safari")),
                         call(dict(command="place", id=8, display="other", mode="keep")),
                         call(dict(command="cancel"))])

    def test_no_retry(self, generate):
        generate.side_effect = brain.ModelError("offline")
        with patch.object(focus.Focus, "handle") as handle, redirect_stdout(StringIO()), \
                patch("builtins.input", side_effect=[TEXT, "exit"]):
            launcher.interact(focus.Focus())
        generate.assert_called_once()
        handle.assert_not_called()

    def test_existing_paths_skip_model(self, generate):
        with patch.object(focus.Focus, "handle") as handle, redirect_stdout(StringIO()), \
                patch("builtins.input", side_effect=["Move Safari to my laptop", "/undo", "exit"]):
            launcher.interact(focus.Focus())
        self.assertEqual(handle.call_count, 2)
        generate.assert_not_called()
