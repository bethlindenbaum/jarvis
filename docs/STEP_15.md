# Step 15.1 · Mac controls during conversation

Run `python3 main.py` or start a Native chat with `python3 main.py --mode native`. In the conversation, try the following lines individually.

```text
/desktop on
Explain how a full adder works.
Open Safari
/windows Safari
Put Safari on the left half of my current screen.
What does the carry output mean?
/undo
/desktop off
```

If Safari has several windows, choose one from the list. Check the preview before approving. Enter declines. An ordinary open focuses an existing window. An explicit new-window request in a running supported app acts immediately. Closed apps require approval. Placement and window state changes still need confirmation.

## Scope

- Direct commands start off. Use `/desktop` for status and `/desktop on` for this session. For a single request, use `/desktop minimize Safari` or `/desktop /windows` without enabling ongoing direct commands. Use `/desktop /undo` for one-shot undo.
- Local, Private, Efficiency, Intelligence, Native and the original Codex chat share the bridge. The isolated routing trial and desktop simulator remain separate. Desktop commands require interactive input. The dedicated launcher still works.
- The bridge handles recognized typed commands before chat routing. It does not execute model replies, saved messages or quoted history. Desktop results, approval answers and window lists stay outside chat history. Wayne can continue the previous conversation but the model cannot see what happened on the desktop.
- The bridge recognizes a limited set of direct phrases. Some placement requests use verified local Ollama for a suggestion. Unrecognized plain text can go to the active chat provider. Use the explicit `/desktop` prefix to ensure a request cannot fall through to chat. Avoid ambiguous references such as “that one” and use a window number.
- Use `/desktop off` to clear window references and undo history. Switching providers inside a routed conversation retains the session. Ending the session drops its desktop state. Clearing conversational history alone does not disable controls.

See [window controls](STEP_14_9.md) and [reliability limits](STEP_14_10.md). Run `python -m unittest tests.test_desktop_chat` for mocked chat, command and cancellation tests.
