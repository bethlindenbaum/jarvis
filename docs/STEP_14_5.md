# Step 14.5 · Switching to existing apps and windows

Run `python3 main.py --mode launch` in an interactive Mac terminal. Use `focus Safari` or `switch to Safari` to bring a running app forward. Use the exact localized app name shown by inventory's `/running` command. An app-level result verifies only the foreground application. It does not establish a particular window is visible. This command does not issue a launch or create a window.

## Selecting a specific window

1. Enter `/windows Safari` in **launch** mode. It lists standard Accessibility windows for the named app, with position, size and state. No window titles are read.
2. Use a number from that list, for example `/focus #2`. These session numbers are independent of the system IDs shown by **inventory**. Window numbers stay stable across lookups within the same launcher session while macOS retains the window reference. If two windows look identical by geometry, do not guess.
3. Check the preview. It states whether a minimized window will be restored. Type `y` or `yes` within 60 seconds to approve once. Any other answer declines.
4. Return to the launcher and type `/back` to propose returning to the target active immediately before the last verified switch. This can be your terminal or editor because typing there brings it forward. The previous target is session-local. If Wayne could not observe an exact focused window, it remembers the previous app only.

The Swift helper retains native app and window references while the launcher is open. It rejects closed, replaced or changed targets. After a switch it checks the frontmost application and, for a selected window, checks Accessibility's focused window and minimized flag. Failure to verify can mean a partial change. There is no automatic retry. An app may decline focus, especially across Spaces or when a modal dialog is open.

## Accessibility

App activation works without new permission in the development test. Individual windows require macOS Accessibility trust for the process hosting the helper. Refer to [Apple's Accessibility permission guidance](https://support.apple.com/guide/mac-help/mh43185/mac). Only authorize a host you trust. Restart the launcher after a permission change. A terminal in VS Code can have different access from Terminal or a separate test process. The helper never requests access itself. No Screen Recording permission, cloud model or new library is involved.

## Verification

Run `python -m unittest tests.test_focus tests.test_launcher` for offline checks. The optional `python -m benchmarks.mac_focus --run` changes real focus. It tests a canceled Safari switch, rejects a repeated decision, attempts approved app activation and returns to the previous target when available. It does not start a closed Safari instance. Individual-window checks need an accessible host. To test, list two Safari windows of different sizes, focus one, list again and focus the other. Manually minimize one before listing again to check restoration. Close a listed window before selecting it to check stale-target rejection.

Step 14.5.1 covers creating additional windows and the behavior of ordinary open requests. No assumptions about multi-window support are made from the number of currently open windows.

## Live results · December 28, 2026

Before Accessibility was enabled, application focus and previous-target return succeeded. Window selection reported access unavailable. Once trusted, the helper listed a single standard Safari window. It verified exact window activation and returned to the prior target. In a second run it rejected an earlier preview after the window was minimized, then verified restoration, focus and return. Multiple concurrent standard windows of the same app were tested with fixtures only. All 417 automated tests passed.

Optional live benchmarks require approval for real desktop changes. `python -m benchmarks.mac_window_focus --run` switches to the unique existing non-minimized Safari window and attempts to switch back. `python -m benchmarks.mac_restore --run` briefly minimizes that window to test stale state rejection and restoration. Both require Safari to be running in the background with one standard window. The restore fixture tries to unminimize it on normal cleanup if needed.
