# Step 14.4 · Read-only window discovery

Use `python3 main.py --mode inventory` and enter `/windows Safari` or `/windows`. Each command gets a fresh local window and display snapshot. The optional case-insensitive app-name substring is filtered in Python. The inventory overview remains a separate snapshot, updated by `/refresh`.

The helper selects normal-layer records belonging to regular apps and returns only window number, owner process ID, app name, bounds, onscreen flag, app hidden state and whether the owner is the frontmost app. Window titles, browser URLs, screenshots and document contents are not requested for display or passed to Wayne. No model, disk history or new permission is involved. Local output can remain in terminal scrollback.

Window numbers distinguish records and are temporary. Never use an old number alone to target a future action. Multiple records can belong to a single process, including auxiliary panels. A tab is not necessarily a window. Frontmost app does not identify its focused window. Onscreen can include obscured windows. Offscreen does not establish minimization or a specific Space. An empty filtered result does not establish that an app is closed.

Display numbers follow the snapshot's x then y order. Bounds are logical points. The largest positive intersection identifies the main display for the rectangle. Other overlaps and ties are shown. Offscreen bounds indicate geometry only. Live cross-checks compared two captures and the regular app list, using aggregate results only. The two-screen and vertical arrangements were tested with fixtures.

## Requested behavior for subsequent launcher and focus work

| Request and state | Desired outcome |
| --- | --- |
| “Open another Safari window” or “Open a new Safari window” | For a supported app, create one additional window without asking again whether a new window is wanted. Preserve original windows. |
| “Open a Safari window” with a usable window already open | Ask “Safari already has a window open. Would you like another?” Declining must leave the current windows intact. |
| Open an already-running single-window app | Say it is already open and bring the existing window to the front. |
| Running app with no usable window | Reopen or create its first window where supported. Do not treat the running process as a window. |
| Unknown capability or uncertain window state | Clarify or report uncertainty without guessing or launching a second app instance. |

Intent clarification and authorization are separate. Retain the current one-time approval policy until configured permissions explicitly permit the action. Use app-specific capability evidence. Check window identities before and after creation, preserve the original set and distinguish new windows from new tabs. Verify focus independently. Never infer support for multiple windows from a raw record count. These are future behaviors. This step does not change the launcher or focus any window.

## Verification

Run `python -m unittest tests.test_windows` offline. On a Mac with Swift developer tools, `python -m benchmarks.mac_windows --run` compares real snapshots without printing individual records. IDs can change between samples. The next step is controlled focus and switching with a separate review of any additional access needed.
