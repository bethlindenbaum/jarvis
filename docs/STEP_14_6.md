# Step 14.6 · Move and resize one Mac window

Run `python3 main.py --mode launch` in a terminal with Accessibility permission. Use `/windows Safari` or `/windows TextEdit`. Pick the number on the desired row. Window numbers stay stable across lookups within the same launcher session while macOS retains the window reference. These numbers are local to this launcher session.

| Example | Effect after approval |
| --- | --- |
| `/place #2 external keep` | Center on the external display without resizing. Reject if too large. |
| `/place #2 macbook left` | Fit the left half of the built-in display. |
| `/place #2 external right` | Fit the right half of the external display. |
| `/place #2 macbook fill` | Fill usable space without entering full screen. |
| `/undo` | Preview the last supported window change, including minimize and restore. |

Each preview shows the app, dimensions and desktop coordinates in logical points. Enter y or yes within 60 seconds to approve once. Enter alone declines. The helper checks the original window, frame and available display areas again before applying. Display selection requires exactly one match. Left and right refer to halves of the named display. The usable area accounts for the menu bar and Dock.

Use standard, non-minimized windows outside full screen. Some apps impose size limits. Wayne reports the measured frame and allows one point per edge for placement rounding. Larger differences are reported as partial changes. Undo requires an exact restoration. The helper retains up to ten changed frames locally until exit, including measurable partial changes. If the latest window moved independently, closed or its display configuration changed, undo refuses to overwrite the new state. A helper restart loses the stack. Check the desktop manually after an unverifiable result.

This mode does not use a language model or inspect document contents. It does not switch Spaces or arrange multiple windows in one command.

Run `python -m unittest tests.test_placement` for offline tests. The optional `python -m benchmarks.mac_placement --run` temporarily moves a real TextEdit window, checks cancellation and replay protection, then verifies undo.
