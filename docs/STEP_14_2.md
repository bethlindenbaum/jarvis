# Step 14.2 · Read-only Mac inventory

Run `python3 main.py --mode inventory` from the activated environment. This separate terminal mode uses the Mac's installed Swift developer tools. It does not call a language model, open applications, capture screen contents, collect window titles, or request macOS permissions. Names appear locally in the terminal and may remain in scrollback. Wayne does not write the inventory to disk or attach it to conversations.

| Command | Snapshot information |
| --- | --- |
| /show | Counts, frontmost application and display layout |
| /apps | Distinct app bundle names from standard application folders |
| /apps safari | Case-insensitive substring filter |
| /running | Regular running graphical applications |
| /active | Frontmost app at capture time, often the terminal or editor |
| /displays | Active screens, primary display, positions and current mode |
| /access | Whether macOS reports Accessibility trust for the inventory helper |
| /refresh | Replace the snapshot. Failed refresh discards stale results |
| exit | Discard the snapshot and exit |

The Swift helper queries NSWorkspace, NSScreen and Core Graphics. It searches /Applications, /System/Applications and the user's Applications folder, counting linked bundles and skipping package contents. This excludes arbitrary install locations, background services and many embedded helpers. Distinct installations with identical names collapse into one entry. A name alone is not sufficient identification for a future launch.

Coordinates are logical desktop points with the primary display at (0, 0). A left display can have a negative x. Mode pixels can differ from logical points and from physical panel resolution. Active screens may exclude disconnected or mirrored displays. Positions reflect macOS configuration, not sensor measurements. Display numbers are snapshot-local.

The helper checks AXIsProcessTrusted without prompting. Individual window inspection and manipulation will require separate design and testing of the Accessibility API under the eventual host. No Accessibility or Screen Recording permission is needed for this inventory. Do not grant permissions for Step 14.2.

## Verification

Run `python -m unittest tests.test_inventory` offline. On macOS, `python -m benchmarks.mac_inventory --run` compares two captures with system_profiler, lsappinfo and top-level app directories. It reports counts and display geometry, without app names. In the development check the frontmost name and active screen count matched, all 89 top-level names were present and repeated captures agreed. Physical multi-display operation remains to be verified. Automated fixtures exercise left, right, above, below, overlap and single-screen cases.

Step 14.3 is the proposed first real app launch. Keep it separately authorized and verify application identity before and after launch.
