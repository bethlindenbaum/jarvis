# Step 14.1 · Desktop simulator

Run `python3 main.py --mode desktop`. This is a separate process mode. It has no macOS desktop bindings, permission requests, real applications, file tools, Codex connection or persistent layouts. Exiting discards all changes. Plain requests use an installed local Ollama model and only the fictional inventory. Slash commands need no model.

## Try it

1. Enter `Move Safari to my laptop.` or `/place w1 macbook keep`. Check the preview. Press Enter to decline.
2. Enter `/place w1 macbook left` and type `y`. Use `/show` to see Safari on the left half of the right-hand screen.
3. Enter `/undo` and approve. Check the original position with `/show`.
4. Try `/open Calculator`, `/focus w2`, `/minimize w3`, `/restore w3` or `/place w2 external fill`. Fill uses a window within the display.
5. Type `/stop` at a confirmation or press Ctrl+C to cancel. Type `exit` to leave.

## Decisions

Beth normally uses two displays, external on the left and MacBook on the right, primarily Safari, no separate tiling utility and rarely full-screen apps. Whether she uses multiple virtual desktops is unknown. Dimensions, apps and current focus in this fixture are invented. External spans logical x positions −1920 through −1, MacBook starts at 0. No assumption about actual resolution or primary display.

Use macOS first with a portable action interface, Python orchestration and native helpers where justified. Support ordinary applications with optional integrations. Start with explicit approval, later configurable by application and action. Suggest useful routines, save layouts only on request and require deliberate activation for gestures. Allow contextual references when unambiguous, otherwise ask. Support physical display positions, names and numbers as real discovery matures. Keep desktop details local by default and expose only approved sanitized context to cloud models. Stay terminal-first and introduce visual previews as needed. Keep future high-frequency gesture movement local.

## Contract

A model or direct command proposes one action. A local controller resolves the target, calculates the expected state and issues a one-use preview. Only a separate user decision can apply it. An expired, denied or changed proposal does nothing. A successful operation requires the observed state to match the entire expected state. Partial results are unverified and invalidate undo. The backend is an in-memory state swap. This establishes controller behavior, not evidence that macOS honored an operation.

Undo keeps at most ten reversible snapshots. Opening an already-running app focuses its window. Opening a new app clears undo history to avoid closing anything implicitly. A stop cancels pending work. There are no background workflows or global hotkeys.

Local suggestions can be wrong. Inspect the preview before approving. No multi-step execution, implicit target selection, live app discovery, saved layouts, or Native-mode desktop tools in this milestone. Step 14.2 should begin with read-only discovery and a separate review of what may leave the Mac.

## Verification

Use `python -m unittest tests.test_desktop` offline. Run `python -m benchmarks.desktop_simulation --run` for local model interpretation. The benchmark never approves proposals. A negative case passes if no valid action reaches the preview, including rejection by the controller.
