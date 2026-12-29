# Step 14.7 · Placement in everyday language

Start `python3 main.py --mode launch`. Try one request at a time.

- Move Safari to my other monitor.
- Put VS Code on the left half of my external monitor.
- Move TextEdit to my laptop.
- Make Safari fill my current screen.
- Put #2 on the right half of my MacBook.
- Move that window back.

Use the running app's name or a number from the latest launcher listing. Window numbers stay stable across lookups within the same launcher session while macOS retains the window reference. Browser means Safari. If several windows match, choose a number from the displayed list. This only selects a window. Check the separate preview and type y to apply once or press Enter to cancel.

A move without a size request centers the window and keeps its size. The current display has the largest overlap with the window's frame in usable screen space. Other requires exactly two displays and a unique current display. For ties or an offscreen window, name the destination explicitly. Back in “Move that window back” means the latest supported window change, while /back restores focus.

The launcher uses a small local grammar for single placement requests. It supports move, put, place, send, center, maximize and half-screen tiling, with optional polite phrasing. It does not provide unrestricted conversation or send desktop metadata to a model. Use the [explicit commands](STEP_14_6.md) for unsupported phrasing.
