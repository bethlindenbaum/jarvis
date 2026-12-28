# Wayne architecture

## Native sessions · Step 13.11

[Native terminal](../wayne/native/terminal.py) → local catalog and preview → approved new, copy, fork or resume → saved Codex thread. Native bypasses sampling and routing. Only Wayne-owned threads with a matching completed turn can be reopened directly. [Tests, privacy and limitations](STEP_13_11.md).

## Interactive sessions · Step 13.9

The [mode selector](../wayne/routing/modes.py) offers Efficiency on interactive startup. A session begins only after cloud approval or explicit Private selection. Private never connects to Codex. The original local terminal remains available. [Evaluation and decisions](STEP_13_9.md) explain the tradeoffs.

The terminal delegates to [local services](../wayne/routing/services.py) first. Explicit memory sharing uses a single approved snapshot, independent of ordinary dialogue. The [session loop](../wayne/routing/trial.py) checks eligibility, ranks providers and enforces quota, fallback and transfer decisions. Only a successful reply commits to [conversation state](../wayne/routing/conversation.py). The display transcript is separate from provider working history. The isolated trial uses the same core without services. The original local terminal and standalone Codex mode still have separate transcript and recap behavior.

## Original terminal · Step 10.19

```text
Terminal → main.py → /provider codex → codex_chat.py → thread/sample
                   → local commands or conversation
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
- **Continuity.** Normal exit can replace the latest recap. A simple resume request displays that recap directly. Combined requests use it as approximate background. A separate opt-in handoff in SQLite can be loaded in either provider. There is no full persistent transcript or per-project history.

## Step 10.19 · Dependency decision

[Source review and decision record](STEP_10_19.md). Keep Wayne’s runtime independent of OpenJarvis and OpenUltron. Keep policy decisions in Python, retain manual provider selection, and evaluate routing suggestions offline. Reconsider an isolated component only against a specific measured need.

## Step 10.11 · Architecture decision

Wayne will manage the conversation locally. Beth can select Codex for deeper reasoning, teaching and coding discussions, or Ollama for offline and private chat. Use manual selection first. Start each session locally until Beth explicitly chooses otherwise. Keep the active provider visible. The [benchmark](BENCHMARKS.md) favored Codex for engineering accuracy and Qwen for responsiveness.

The terminal starts locally. In Codex mode, `local_recall.py` handles explicit memory commands and recognized statements locally. A confirmed `/share` request sends one snapshot separately and skips the history append. Codex mode uses a separate conversation loop with no access to the local transcript. The Step 10.13 agent turn adapter remains limited to synthetic checks. The interactive path only uses `thread/sample` for dialogue. The installed CLI requires a persistent root thread for sampling. Its only saved exchange is a fixed readiness check. Resume can restore environment access, so Wayne clears the selection and checks the loaded thread before sending input. It checks the starter again after each response. This checks the visible thread, not provider-side logs.

The experimental protocol returns text or no answer for a tool attempt. Wayne never retries via an agent turn. The sample prompt includes a bounded JSON list of role-labeled messages. Only an explicitly resumed note can carry earlier Ollama text into an ordinary request. The note is attached once per request outside the history window. One-time shares bypass both. Ordinary chat does not use project threads.

```text
Terminal · later voice and gestures
           ↓
Wayne session controller → local commands, facts and recap
           ├─ context selection → chosen chat provider → reply
           └─ proposed action → permission check → scoped tool → verification
```

### Separate chat from memory processing

Step 10.12 separates memory inference from chat in `brain.py`. Memory requests use a dedicated local Ollama client and `MEMORY_MODEL`. The client checks installed model metadata and refuses remote aliases. Only Ollama chat receives automatically retrieved facts and notes.

| Purpose | Execution | Data boundary |
| --- | --- | --- |
| Commands, transcript recall and direct facts | Local Python and SQLite | No model request |
| Memory selection, rolling notes and exit recap | Local processing, Ollama where required | Never fall back to Codex |
| Conversation and teaching | Selected Ollama or Codex adapter | Only context allowed for this provider |
| Project investigation and edits | Future dedicated task runner | Explicit workspace, thread and permissions |

Keep names and tone in `personality.py`. Preserve the existing `Reply` and `ModelError` interface. Each adapter owns its model name, input estimate and supported options. Reject unsupported requirements explicitly. Report unknown token counts as unknown. Keep structured memory calls on their local settings even when chat changes.

### A conversation turn

1. Handle local commands and direct lookups first. Keep their results local, including on subsequent turns.
2. When Beth selects Codex, explain that the configured persona including names and subsequent chat messages go to OpenAI using the signed-in Codex account. Start a fresh context. Do not forward earlier local turns, summaries, retrieved facts, project files or database content by default. Preview and request permission for any additional context.
3. Build each request from eligible turns only. Preserve speaker roles and keep user material out of developer instructions. The prototype's scripted examples are for evaluation only. Keep dialogue in process memory, separate from project work. If tool isolation cannot be enforced, keep the integration limited to synthetic tests. Read-only mode alone permits reads.
4. Match streamed events to the active thread and turn. Commit completed exchanges only. On cancellation, timeout, lost sign-in or exhausted quota, discard partial output from history, close the failed connection and retain completed exchanges in the running session. A fresh connection rechecks authentication, permissions and starter isolation before any explicit retry. One-time shares never enter retry state. Never silently switch providers or replay the request.
5. Switching providers or clearing chat ends the active conversational context. Clear provider-specific notes and cached context too. Preserve saved SQLite facts. A new session cannot resume an old cloud thread implicitly.

### Project work and future controls

Use a separate, cancellable job for coding tasks. Bind an explicitly selected project directory to a Codex thread ID. Verify the workspace before resuming an existing thread. Never guess from a title or import unrelated conversations. Keep chat available while jobs run.

Start with authorized read-only investigation. Show the proposed diff and affected paths. Bind approval to that exact change and current file contents. Denial, cancellation, a changed file or an unexpected request stops execution. Apply only the reviewed change through a scoped executor. Check the resulting diff and report which tests actually ran. A model's claim of success is insufficient.

Use the same action registry for terminal, speech and gesture input. Each action declares its target, required permission, executor and result check. For example, a window move succeeds only after checking its resulting position. Keep model output separate from approval events.

## Step 12.3 · Permission policy

The [registry](../wayne/actions/registry.py) declares a specific permission for each operation. The [policy](../wayne/actions/permissions.py) classifies that permission and independently checks eligibility. Levels are descriptive. Approval at one level never grants access to another operation.

| Level | Example scope | Current policy |
| --- | --- | --- |
| Read only | Read one fictional project file | Simulate once after approval |
| Desktop interaction | Open one application | Blocked |
| Modify data | Edit one file | Blocked |
| Execute code | Run one command | Blocked |
| Destructive | Delete one file | Blocked |
| Unknown | Missing or unrecognized permission | Blocked |

The simulation records the original operation and target separately from the preview. It consumes the pending decision under a per-session lock, checks the exact preview and target, and uses the recorded target for dispatch. It checks permission before proposing and again before dispatch. A decision consumes the pending proposal even on denial. Only the internal `Decision.APPROVE_ONCE` event is accepted. The local terminal handler creates the event only from a direct affirmative answer at the simulation prompt. It never translates model output into approval. No live action tools are connected.

## Step 12.10 · Readiness review

**Ready for integration design and isolated tests. Real project access stays disabled.** The simulator validates fictional identifiers. It provides no filesystem containment or authorization for real paths.

| Check | Evidence and limits |
| --- | --- |
| Unsupported intent | Direct Falcon deletion and a combined read/delete now stop locally, before a preview or model request. Ambiguous reads still ask for one target. Recognition is phrase-based. Unrecognized text can still reach the selected model. |
| Privacy | Recognized simulation requests stay out of model history. The local action log displays exact targets for this session only. The model cannot inspect the fictional file contents or log. |
| Scope and approval | The registry permits one simulated read. Denial, cancellation, replacement, replay, simultaneous decisions and provider switches are covered by tests. Typed decisions are an application boundary, not an OS sandbox. |
| Verification and recovery | Fixture reads compare the target and contents with the in-memory table. Failed checks withhold content, consume approval and allow another request. This cannot establish the identity or freshness of real files. |

### Before enabling real reads

1. Bind a user-selected workspace to a read-only tool. Test access outside the root, symlinks, changed targets between preview and read, special files, sensitive paths, oversized files and binary data in a disposable workspace.
2. Treat model proposals and file contents as untrusted. Validate every requested operation against the registry. Reject unsupported combinations without partial execution. Keep direct user approval separate from model output.
3. Separate permission to read locally from permission to send data to Codex. Preview the exact selected content and destination. Test denial, retry, history and handoff isolation.
4. Verify the actual result before reporting success. Keep writes, commands and deletion unavailable pending separate designs and tests.

## Step 13.1 · Workspace preflight

[Workspace](../wayne/actions/workspace.py) is internal and disconnected from both chat loops. Tests select a disposable folder explicitly. No real project has been selected. The initial policy targets macOS and requires an absolute directory with no symlink components. Directory descriptors anchor each lookup. A preview includes the root, exact relative path and byte count. Confirmation consumes the preview and checks the root and file identity, size and timestamps again.

Initial conservative defaults allow common source and documentation extensions, ASCII path components, regular files with a single link on the same device and up to 128 KiB. Hidden paths and common credential names are rejected. Names alone cannot detect secrets. The UTF-8 and control-character check runs on supplied bytes only. Tests use synthetic bytes.

### Consent and next integration

1. The user selects a project. A model may propose a relative path but cannot select or expand the workspace.
2. Preview the exact local target and request one direct decision. The current metadata check grants no subsequent right to open a path. The local reader consumes approval and checks the opened descriptor in the same operation, verifies it again after a bounded read and withholds changed or invalid data. Never reopen by pathname based on a prior successful check.
3. Keep results local by default, outside model prompts, recaps and history. Cloud sharing remains unavailable. It will need a separate preview of the exact content, destination and purpose, with independent single-use approval. Neither switching providers nor approving a local read permits upload.
4. For compound requests, validate all proposed operations before dispatch. Report unsupported parts and stop. Model output and file contents cannot grant permissions.

## Step 13.2 · Local reader

The standalone [demo](../benchmarks/check_workspace.py) creates its own project. It requests one decision for a real file. The reader opens it read-only relative to a validated directory, refuses symlinks and checks descriptor metadata against the preview before reading. Reads stop at the expected size plus one detection byte. A final descriptor and path check precedes UTF-8 validation. The result goes only to the demo terminal. No reader is registered with chat.

The preview binds file identity and metadata, not a frozen snapshot of the contents. This is a guard against accidental changes in a local project, not isolation from a hostile filesystem or a replacement for OS permissions.

## Routing preferences

Step 13.5.1 records Beth's choices for future opt-in automation in `config.ROUTING`. Manual provider selection and all current consent prompts remain in effect.

1. Prioritize reasoning quality for substantive tasks. When quality is ambiguous, prefer eligible Codex. A simple greeting alone should not pin later work to Ollama. This preference never resolves privacy uncertainty in favor of sharing. Use deterministic local operations when appropriate.
2. Prefer Ollama for simple exchanges and Codex for nuanced or emotionally complex conversation.
3. In authorized auto mode allow ordinary cloud chat without asking each turn. Keep private and uncertain inputs local until permitted.
4. Include persona, names and relevant turns from authorized conversation only. Ask separately for saved preferences, project descriptions and summaries by default. Files and screen contents need explicit approval. Camera and microphone need separate permissions. Never automatically share credentials. Unknown categories stay local.
5. Show switches during development. Support verbose diagnostics and hidden routing notices without hiding consent prompts.
6. When Codex is unavailable, allow local fallback for simple new tasks. Ask before downgrading complex work. Never silently replay failed or consequential requests.
7. Allow escalation on evidence such as failed independent verification only within privacy, usage and approval constraints. Never reuse a one-time share.
8. Adapt to remaining allowance when reliable information exists. Otherwise conserve moderately. The trial checks `account/rateLimits/read` before potential Codex dispatches. Only an explicit `ordinaryUsageAllowed` value changes a known block. Percentages inform the low-usage prompt and never imply recovery. Account payloads stay out of dialogue and logs.

### Provider inventory

The [registry](../wayne/routing/registry.py) separates passive capabilities from a point-in-time availability check. Preferred tasks reflect Beth's routing choices and previous evaluations. They do not exclude either provider from answering other questions. The registry cannot send prompts or grant tool permissions. Memory operations and deterministic local tools are separate from chat providers.

- Ollama describes the configured chat model on the verified loopback endpoint. Its budget is measured in tokens. The installed check rejects cloud aliases and does not test inference. The ordinary chat SDK can use environment-specific endpoints, so private routing must explicitly use the verified transport.
- Codex describes Wayne's text-only adapter. The byte limit is for serialized dialogue and the pair limit is for recent history. Neither measures the model context window or subscription quota. Checking local prerequisites never resumes the starter. Only an existing prepared connection supplies a model name and connected status. A paused connection is never silently reopened.
- Both can suggest and review the Falcon demo under separate consent. Neither gains direct project, desktop or shell access. Availability is not authorization.

### Eligibility before ranking

The Step 13.5.3 evaluator consumes trusted metadata for the whole request and a provider snapshot. It never inspects chat text, contacts providers, transfers context or authorizes an action. Live chat is unchanged. Future callers must derive labels from trusted session state and included context, never from a model's claim of consent.

- Unknown or private scope limits suggestions to the verified loopback Ollama path. An unavailable local model cannot trigger a cloud fallback. The eventual dispatcher must verify the endpoint again before sending.
- Codex requires an enabled cloud conversation, ordinary scope, a connected provider and context permitted by the configured policy. A session decision never satisfies per-request consent. Unknown context and prior local turns cannot be shared automatically.
- File and screen contents, credentials, camera and microphone data are excluded from automatic selection for both models. Falcon demos and deterministic local commands remain in their existing flows.
- Manual overrides narrow candidates. If nothing qualifies, stop. Never discard required context or substitute another provider to force a match.
