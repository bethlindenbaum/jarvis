from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import call, patch

from wayne.desktop.focus import Focus, request


class PlacementTests(TestCase):
    def test_parser(self):
        for screen in ("external", "macbook"):
            for mode in ("left", "right", "keep", "fill"):
                self.assertEqual(request(f"/place #23 {screen} {mode}"),
                                 dict(command="place", id=23, display=screen, mode=mode))
        self.assertEqual(request("/undo"), dict(command="undo"))

    def test_invalid(self):
        for text in ("#0 macbook left", "#-2 external right", "#1 external left and quit",
                     "Safari macbook fill", "#2 unknown left", "#1 external fill\ny"):
            self.assertIsNone(request("/place " + text))

    def run_layout(self, answer, status, text="/place #2 external right"):
        helper = Focus()
        preview = dict(status="layoutPreview", name="Safari", before="100 × 200", after="500 × 600")
        with patch.object(helper, "call", side_effect=[preview, dict(status=status, geometry="500 × 600")]) as rpc, \
                patch("builtins.input", side_effect=[answer]), redirect_stdout(StringIO()) as out:
            helper.handle(request(text))
        self.assertIn("100 × 200 → 500 × 600", out.getvalue())
        return rpc.call_args_list, out.getvalue()

    def test_cancel(self):
        for answer in ("", "no", "y and quit", EOFError, KeyboardInterrupt):
            calls, output = self.run_layout(answer, "cancelled")
            self.assertEqual(calls[-1], call(dict(command="cancel")))
            self.assertIn("Cancelled", output)

    def test_approve_and_undo(self):
        for text in ("/place #2 external right", "/undo"):
            calls, output = self.run_layout("YES", "placed", text)
            self.assertEqual(calls, [call(request(text)), call(dict(command="applyLayout"))])
            self.assertIn("Verified placement", output)

    def test_failed_verification(self):
        for status in ("partial", "changed", "unchanged", "layoutUnknown"):
            calls, output = self.run_layout("y", status)
            self.assertEqual(len(calls), 2)
            self.assertNotIn("Verified", output)
            if status == "partial":
                self.assertIn("/undo", output)

    def test_unavailable(self):
        for status in ("unsupported", "display", "changed", "same", "tooLarge", "emptyUndo"):
            helper = Focus()
            with patch.object(helper, "call", return_value=dict(status=status)) as rpc, \
                    patch("builtins.input") as ask, redirect_stdout(StringIO()):
                helper.handle(request("/undo"))
            ask.assert_not_called()
            rpc.assert_called_once()


class NativeGeometryTests(TestCase):
    def test_swift_geometry(self):
        import subprocess
        import sys
        from pathlib import Path
        if sys.platform != "darwin":
            self.skipTest("Swift Mac geometry")
        src = (Path(__file__).resolve().parents[1] / "wayne/desktop/focus.swift").read_text()
        functions = src[src.index("struct Display:"):src.index("func displays(")]
        functions += src[src.index("func destination("):src.index("func eligible(")]
        functions += src[src.index("func matchesPlacement("):src.index("struct Layout {")]
        import tempfile
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        subprocess.run(["/usr/bin/swift", "-module-cache-path", cache.name, "-"], input="import AppKit\n" + functions + """
let left = Display(id:1, builtin:false, area:CGRect(x:-1000,y:0,width:1000,height:800))
let right = Display(id:2, builtin:true, area:CGRect(x:0,y:0,width:1000,height:800))
let split = CGRect(x:-200,y:0,width:400,height:400)
precondition(destination([left,right], split, "other") == nil)
precondition(destination([right,left], split.offsetBy(dx:1,dy:0), "other") == left)
precondition(destination([left,right], split.offsetBy(dx:-1,dy:0), "current") == left)
precondition(destination([left], left.area, "other") == nil)
precondition(destination([left,right,left], right.area, "other") == nil)
precondition(destination([left,right], right.area, "external") == left)
precondition(destination([left,right], right.area.offsetBy(dx:2000,dy:0), "current") == nil)
let screen = CGRect(x:-1501, y:-250, width:1501, height:900)
let frame = CGRect(x:50, y:10, width:500, height:400)
precondition(placement(frame, screen, "left") == CGRect(x:-1501,y:-250,width:750,height:900))
precondition(placement(frame, screen, "right") == CGRect(x:-751,y:-250,width:751,height:900))
precondition(placement(frame, screen, "fill") == screen)
precondition(placement(frame, screen, "keep") == CGRect(x:-1001,y:0,width:500,height:400))
precondition(placement(screen, frame, "keep") == nil)
precondition(placement(frame, screen, "arbitrary") == nil)
precondition(matchesPlacement(frame.offsetBy(dx:1,dy:0), frame))
precondition(!matchesPlacement(frame.offsetBy(dx:0,dy:2), frame))
""", text=True, check=True, timeout=30)
