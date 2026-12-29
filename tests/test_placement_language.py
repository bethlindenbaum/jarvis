from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import call, patch

from wayne.desktop.focus import Focus, request


class LanguageTests(TestCase):
    def test_combinations(self):
        for verb in ("Move", "Put", "Send", "Place"):
            for app, name in (("VS Code", "Visual Studio Code"), ("Safari", "Safari"),
                              ("TextEdit", "TextEdit"), ("Preview", "Preview")):
                for screen, display in (("laptop", "macbook"), ("other monitor", "other"),
                                        ("external display", "external"), ("current screen", "current")):
                    for layout, mode in (("", "keep"), ("the left half of ", "left"),
                                         ("the right side of ", "right")):
                        text = f"Wayne, could you please {verb} {app} on {layout}my {screen}?"
                        self.assertEqual(request(text), dict(command="place", name=name,
                                                            display=display, mode=mode))

    def test_other_forms(self):
        self.assertEqual(request("Move that window back."), dict(command="undo"))
        self.assertEqual(request("Make #2 fill my external monitor"),
                         dict(command="place", id=2, display="external", mode="fill"))
        self.assertEqual(request("Maximize the Safari window on my MacBook"),
                         dict(command="place", name="Safari", display="macbook", mode="fill"))

    def test_reject(self):
        for text in ("Move Safari", "Move Safari to my monitor", "Move Safari and Mail to my laptop",
                     "Move #0 to my laptop", "Move Safari to my laptop and close it",
                     "Move Safari to my laptop\ny", "Move Safari to my laptop; quit",
                     "Move all Safari windows to my laptop", "Don't move Safari to my laptop",
                     "Maximize Safari on the left half of my laptop"):
            self.assertIsNone(request(text), text)

    def run_case(self, ids, answers):
        rows = [dict(id=i, name="Safari", minimized=False, focused=False, geometry="500 × 600") for i in ids]
        replies = [dict(status="listed", windows=rows),
                   dict(status="layoutPreview", name="Safari", before="A", after="B", destination="External"),
                   dict(status="placed", geometry="B") if answers and answers[-1] == "y" else dict(status="cancelled")]
        helper = Focus()
        with patch.object(helper, "call", side_effect=replies) as rpc, \
                patch("builtins.input", side_effect=answers), redirect_stdout(StringIO()) as out:
            helper.handle(request("Move Safari to my other monitor"))
        return rpc.call_args_list, out.getvalue()

    def test_multiple(self):
        calls, output = self.run_case([4, 7], ["#7", "y"])
        self.assertEqual(calls, [call(dict(command="list", name="Safari")),
                                 call(dict(command="place", id=7, display="other", mode="keep")),
                                 call(dict(command="applyLayout"))])
        self.assertIn("External", output)

    def test_selection_never_approves(self):
        for answer in ("", "y", "4 and 7", "1", EOFError, KeyboardInterrupt):
            calls, _ = self.run_case([4, 7], [answer])
            self.assertEqual(len(calls), 1)
        calls, _ = self.run_case([4, 7], ["4", ""])
        self.assertEqual(calls[-1], call(dict(command="cancel")))

    def test_single_and_missing(self):
        calls, _ = self.run_case([3], ["n"])
        self.assertEqual(calls[-1], call(dict(command="cancel")))
        calls, _ = self.run_case([], [])
        self.assertEqual(len(calls), 1)
