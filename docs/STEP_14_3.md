# Step 14.3 · Approved Mac application launches

This records the original launch behavior. For running apps, [Step 14.5.1](STEP_14_5_1.md) supersedes the no-op behavior described below.

Start `python3 main.py --mode launch` in an interactive Mac terminal. This mode can open real apps. The separate `desktop` simulator and `inventory` reader retain their existing behavior. Native chat has no launch tool.

Type `Open Calculator`, `Open TextEdit` or `Open Safari`. Launch and /open also work. Commands are case-insensitive. A closed app gets one approval prompt. Type y or yes within 60 seconds to approve. Enter, Ctrl+C at the approval prompt and all other answers decline. Type exit at the main prompt to leave. A running app is left alone. For example, asking to open Safari when it is already running will not focus it or create a new window.

The helper accepts only three fixed Apple application locations and bundle IDs. The Safari path uses the system Cryptex location verified on this Mac. On systems where an app is elsewhere it may be unavailable. No arbitrary paths, arguments, websites, documents or combined commands are accepted. An app can restore prior windows or make its own network connections as part of normal startup. The launcher itself uses no model or cloud service.

Wayne checks the expected bundle ID and running process location before offering an action. The local decision is single-use. The Swift helper checks again just before asking NSWorkspace to launch the app. A fresh observation must find the matching application with launch complete. Verification may be polled up to three times. A launch is never automatically repeated. A timeout after dispatch may mean the application did open. Inspect it before trying again.

This verifies running state only. It does not verify window visibility, restore minimized windows, close apps or undo a launch. No Accessibility or Screen Recording permissions are required. Individual windows are part of Step 14.4.

## Tests

Run `python -m unittest tests.test_launcher` for 15 tests using mocked operating-system calls. The live check on this Mac declined Calculator first, approved it once and verified that requesting it again did not launch it again. The empty confirmation declined TextEdit and the running Safari instance was left alone.
