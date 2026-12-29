# Step 14.9 · Window controls

Start `python3 main.py --mode launch` with macOS Accessibility access. Type `/windows Safari` and use a number from that listing. Window numbers stay stable across lookups within the same launcher session while macOS retains the window reference.

| Action | By number | By name |
| --- | --- | --- |
| Send to Dock | `/minimize #1` | Minimize Safari |
| Bring back from Dock | `/restore #1` | Restore Safari |
| Fill the usable display | `/maximize #1` | Maximize Safari |
| Reverse the last supported window change | `/undo` | Undo that |

A named request lists choices if several windows match. Selecting one does not approve it. Review the app, number and frame, then type y or yes within 60 seconds. Enter cancels. The helper rechecks the window and state before applying once, then reads the resulting state. It never retries automatically.

Maximize uses the current display and keeps the menu bar and Dock available. Restore reverses minimization. To reverse maximization use /undo. Maximizing a minimized window previews both actions together. Restore first for other layouts. Hidden apps and full-screen windows are unsupported. macOS may label a minimized TextEdit window as a dialog. The launcher includes minimized dialogs in its listing for restoration.

Run `python -m unittest tests.test_window_state` offline. The optional `python -m benchmarks.mac_window_state --run` briefly minimizes and restores one real TextEdit window and compares the initial and final frames and minimized states.

## Step 14.9.1 · Minimized windows and stable numbers

Use `/windows` for all accessible app windows or `/windows Safari` to filter. The global listing includes app names, numbers, geometry and state. Inaccessible apps may be skipped. No titles or contents are requested. Numbers are local to the running helper. After a restart, closed window or replacement, list again.

Try `/minimize Safari`, then `/maximize Safari` or `/maximize #1` using the actual number. One approval covers restoring and filling the selected display. Declining leaves the window minimized. If the minimized frame cannot be read, restore separately. If restoration changes the frame unexpectedly, Wayne stops before resizing. Since 14.9.2, undoing a combined restore and maximize also returns the window to the Dock.

The optional live check `python -m benchmarks.mac_restore_fill --run` exercises a Safari window, checks cancellation and stable numbers across listings, then attempts to restore its original frame and minimized state.

## Step 14.9.2 · Unified desktop undo

Use `/undo` to preview the most recent supported change, then approve once. Minimize and restore reverse each other. Move, resize and maximize return to the previous frame. A combined restore and maximize reverses both changes with one approval.

The launcher keeps up to ten changes in memory. Cancelled and redundant commands do not consume an undo entry. Listing windows leaves history intact. App launches and focus switches are separate. Use `/back` for focus. Restarting the helper clears the stack.

If you resize Safari manually, then ask Wayne to minimize it, undo restores the window at the size you chose. A second undo stops if an earlier placement no longer matches. Wayne leaves that entry in place rather than skipping to a different window.

The opt-in `python -m benchmarks.mac_unified_undo --run` changes a real TextEdit window and uses an independent helper to simulate an outside resize. It checks the final frames and minimized states against the initial listing.
