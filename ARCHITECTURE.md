# Wayne architecture

## Current system · Step 9

```text
Terminal → main.py → local commands or conversation
                      ├─ preferences.py → candidate facts and corrections
                      ├─ memory.py → transcript window and rolling notes
                      ├─ saved_context.py → direct lookup or memory_selector.py
                      ├─ brain.py → Ollama
                      └─ database.py and session_summary.py → data/wayne.db
```

- **Identity.** `personality.py` defines the names and voice. Wayne should be concise in conversation, rigorous when teaching, candid about uncertainty and comfortable disagreeing respectfully.
- **Conversation.** `config.py` sets the provider, model and context budgets. The current window is 4,096 tokens with 1,024 reserved for replies. Older exchanges become bounded notes based on user messages.
- **Memory.** Direct favorite questions can be answered locally. For less direct requests, a local model can select one candidate ID. Python validates it and supplies the stored value. The selector sees preference labels and may see the project title.
- **Writes.** Explicit statements may create facts. Clear corrections can update them. Other conflicting values require confirmation. The app reports database results. Natural-language safeguards remain fallible.
- **Continuity.** Normal exit can replace the latest recap. A simple resume request displays that recap directly. Combined requests use it as approximate background. There is no full persistent transcript or per-project history.

## Proposed design

Wayne owns the conversation, user preferences and permission decisions. A conversational model can delegate a scoped task to Codex. Local tools can handle window control and other actions. Text, speech and gesture inputs should invoke the same actions so permission checks apply consistently.

1. Interpret the request and identify the target workspace, files or windows.
2. Select only necessary context. Keep personal memory local by default. Ask before sending private material to an external provider.
3. Begin coding investigations read-only. Present proposed edits and request approval before applying them. Enforce access in software. Handle denial and cancellation explicitly.
4. Execute within the approved scope. Check the actual result using a diff, test, or resulting window state. Report failures and incomplete work.
5. Keep long-running jobs separate from conversation so Beth can ask questions, interrupt or cancel.

These integrations are planned. The current chat cannot operate the desktop or delegate to Codex. Evaluate the [Codex App Server](https://developers.openai.com/codex/app-server/) for approvals and task events. Treat [Dot](https://help.openai.com/en/articles/20001530-getting-started-with-your-dot) as a comparison until a supported integration is verified.
