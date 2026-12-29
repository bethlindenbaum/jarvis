# Wayne · JARVIS

Wayne is a personal engineering assistant built in Python. The current version runs in a terminal, supports local Ollama and optional Codex text chat, and remembers selected facts across sessions. The long-term goal is a conversational partner that can explain concepts, investigate code, propose changes for approval and interact with a Mac by voice and gesture.

[Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Model benchmarks](docs/BENCHMARKS.md) · [Optional ideas](docs/FUTURE_IDEAS.md)

## Mac controls in chat

Type `/desktop on` in a conversation, then try `Open Safari` or `Minimize Safari`. Use `/undo` to reverse a window change. For a single local request, try `/desktop windows Safari`. [Scope, approvals and privacy](docs/STEP_15.md).

## Choose a session

Run `python3 main.py` in the activated environment. Interactive startup offers **Efficiency**. Answer `y` to allow ordinary cloud chat for that session. Enter or `n` opens the original local terminal. The offer does not save consent. For a strict local-only session, choose Private. See the [Step 13.9 results and limits](docs/STEP_13_9.md).

| Command | Use it for |
| --- | --- |
| `python3 main.py --mode launch` | [Launch three Mac apps](docs/STEP_14_3.md), [focus windows](docs/STEP_14_5.md), [open additional windows](docs/STEP_14_5_1.md) or [move, resize and undo](docs/STEP_14_6.md). Use [minimize, restore and maximize](docs/STEP_14_9.md). Try [Move Safari to my other monitor](docs/STEP_14_7.md). [Local Ollama](docs/STEP_14_8.md) interprets additional placement phrases. Explicit new-window commands act immediately in a running app. |
| `python3 main.py --mode inventory` | [Read-only Mac inventory](docs/STEP_14_2.md) of real apps and displays. Use [/windows Safari](docs/STEP_14_4.md) for a fresh local window snapshot |
| `python3 main.py --mode desktop` | [Simulated desktop](docs/STEP_14_1.md) with local proposals, approval and undo. No real Mac control |
| `python3 main.py --mode native` | [Saved Codex sessions](docs/STEP_13_11.md) with local previews, approved excerpt copies and Wayne thread forks |
| `python3 main.py --mode efficiency` | Local simple conversation and Codex for substantive or uncertain requests |
| `python3 main.py --mode intelligence` | Prefer Codex even for small talk, with availability and usage checks |
| `python3 main.py --mode private` | Only verified loopback Ollama and local services. No Codex connection |
| `python3 main.py --mode local` | Original Ollama terminal, rolling recap and standalone manual switching |

**Native streams replies.** Press Ctrl+C during generation to stop the current answer. Wait for confirmation, then continue the conversation. Use `/timing` for the last response. If a previously interrupted chat offers `recover` in the browser, select it to continue without automatic replay. [Limits and verification](docs/STEP_13_12.md).

**Native has separate controls.** Choose `new` or `browse`. Native chats persist in Codex, including approved shares. Only Wayne-created, unchanged threads support direct resume and fork. Other conversations can supply a reviewed excerpt. The model has no file or desktop tools. The terminal handles desktop requests locally.

Inside the original terminal, `/mode efficiency`, `/mode intelligence` and `/mode private` open fresh sessions. Inside a session, `/provider` shows status, `/history` shows the last 50 completed chat exchanges locally and `/clear` clears the session. The complete display log is never sent as a request. Sessions end with `exit`. Use `/mode off` to return to the original terminal. A private-only launch exits instead. Sessions do not save a recap. Piped input retains the original terminal unless a mode is selected. Set `STARTUP_MODE` in config.py to change the interactive offer.

**Choosing a provider.** In automatic mode, try `/codex Explain how a carry flag works` or `/ollama hello`. Pin a provider with `/routing codex` or `/routing ollama` and return with `/routing auto`. Inside integrated sessions the corresponding `/provider` commands also pin. A local pin keeps the existing cloud connection open. Only Private disables it. `/routing usage`, `/routing reconnect`, `/back` and approved topic transfers work as described below. Provider choice does not select a particular effort setting.

**Memory and actions.** Direct favorite and current-project queries and `/memories` read local storage. Explicit changes require confirmation. To send a fact separately, use `/share ID question` and review the exact preview. Neither side of this share is added to ordinary history. Automated screening cannot detect every sensitive message. Use Private for sensitive text. The existing Falcon simulations, `/actions`, `/propose` and `/review falcon` run separately. Integrated proposals and reviews use local Ollama. The isolated `/routing trial` remains available from the original terminal.

## Project layout

Run commands from the project root. Start Wayne with `python3 main.py`. Edit `config.py` for model settings and `personality.py` for Wayne’s voice.

| Folder | Contents |
| --- | --- |
| [wayne/](wayne/) | Model interface in `brain.py`, Codex integration in `providers/`, and local storage and conversation history in `memory/` |
| [wayne/actions/](wayne/actions/) | Simulated action registry, proposals and single-use decisions |
| [wayne/routing/](wayne/routing/) | Conversation manager, session profiles, availability, routing and trials |
| [tests/](tests/) | Automated tests |
| [benchmarks/](benchmarks/) | Model comparisons, chat evaluations and integration checks |
| [docs/](docs/) | Architecture, roadmap, experiments and future ideas |
| `data/` | Private local database and Codex starter ID |
| `benchmark_results/` | Local evaluation transcripts and measurements |

## Run locally

From the project root, with Python 3.13 and the Ollama application running, use these commands for a fresh setup.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ollama==0.6.5
ollama pull qwen3:4b-instruct
python -m wayne.memory.database
python main.py
```

For an existing installation, run `.venv/bin/python main.py`. In `config.py`, `MODEL` selects the chat model. `MEMORY_MODEL` independently selects the exact installed Ollama tag for local memory processing. Wayne checks this tag on 127.0.0.1:11434 before each memory request. Restart Wayne after changing settings.

### Original local terminal commands

| Command | What it shows or changes |
| --- | --- |
| `/review falcon` | Review a temporary adder and verify a proposed carry fix |
| `/propose Show me the addition logic` | Ask the active model to propose one temporary Falcon file |
| `/simulate read Falcon/src/alu.py` | Preview a fictional file read locally in either chat mode |
| `/actions` | Review the last 50 simulation decisions and outcomes in this session |
| `/actions clear` | Forget the local simulation history |
| `/routing observe on`, `off`, `status` | Compare recommendations with actual replies for this session |
| `/routing trial` | Start a separate automatic chat from Ollama after confirmation |
| `/routing demo` | Explain five offline routing examples |
| `/routing test <message>` | Preview a standalone ordinary request |
| `/routing private <message>` | Preview a standalone local-only request |
| `/provider` | Active chat provider and model |
| `/provider codex` | Confirm a fresh text-only Codex chat |
| `/provider ollama` | Return to a fresh local chat |
| `/memory` or `/memories` | Saved preferences and project facts |
| `/summary` | Latest saved recap |
| `/history` | Current conversation and any rolling notes |
| `/context` | Last model request for a chat reply |
| `/tokens` | Token counts for the last model reply |
| `/clear` | Discards this chat, retaining saved facts and the previous recap |
| `exit` | Attempts to summarize the conversation and closes Wayne |

Ask “Where did we leave off?” to retrieve the last recap. Use `.venv/bin/python -m wayne.memory.database --help` for manual memory management.

## Review the Falcon carry bug

Enter `/review falcon` in either chat mode. This exercise creates a separate temporary copy with a deliberate bug. It accepts no custom file paths. First approve reading the disposable file, then review the exact source and task and decide whether to send them once to the active provider. In Codex mode the usual names and chat instructions accompany the request to OpenAI and the sample uses your allowance. Press Enter to decline either step.

Wayne asks for the current carry threshold and a replacement comparison. A local checker evaluates the comparison against all 65,536 unsigned byte pairs using division and remainder as the reference. It supports only the fixed adder template and a restricted comparison syntax. It never runs model-generated code or applies edits. Reviews stay outside chat history, recaps, model retries and the simulation log. The provider may retain requests and the terminal displays the preview.

## Try automatic routing

From the regular Ollama prompt, enter `/routing trial` and confirm. This opens a separate text-only chat and attempts a Codex connection. If Codex is unavailable, local chat can continue. Try `hello`, `Explain logic gates`, `Why?` and `thanks`. Each reply shows the selected provider. Eligible Codex wins uncertain choices.

**Use only non-sensitive examples.** Confirmation permits any ordinary trial message to go to OpenAI with Wayne’s persona, names and recent turns since the last switch. Codex replies use your allowance. A few obvious private requests are blocked, but Wayne cannot identify every secret. Keep files, credentials and personal data out of the trial.

A switch starts fresh unless you approve a follow-up transfer or resume a paused topic with its original provider. `/clear` resets trial context. `/routing off` or `exit` ends the trial and returns to your original Ollama chat. No trial dialogue goes into Wayne’s saved memories or recap. Tools and memory commands are unavailable inside the trial. Failed requests are never replayed automatically.

### Choose a provider inside the trial

| Command | Effect |
| --- | --- |
| `/routing ollama` | Keep trial messages on local Ollama. The existing Codex connection stays open. |
| `/routing codex` | Keep sending ordinary trial messages to Codex. |
| `/routing auto` | Let Wayne choose again. Each new trial starts here. |
| `/routing status` | Show the current routing mode without sending anything. |
| `/ollama Explain a CPU` or `/codex hello` | In auto mode, choose the provider for this message only. |

A manual choice survives `/clear`. One-message choices return to automatic routing immediately. A related follow-up can still stay with the provider that answered. An unavailable manual choice never falls back to another provider.

### Check availability and recover inside the trial

- `/routing usage` checks Codex included usage and shows the lowest remaining percentage among the reported Codex windows when available. The percentage is not a count of messages. Wayne also checks before a potential Codex request. A missing allowance signal shows as unknown. An explicit block stays in force until the service reports permission again during the trial.
- With adaptive usage, Wayne asks before using Codex at 10% remaining or below. Declining leaves the message unsent. An unavailable Codex route can still handle simple new chat locally, and Wayne asks before moving a substantive new question to Ollama. Manual choices and dependent follow-ups never silently change providers.
- After a Codex failure, use `/routing reconnect` to open a fresh verified connection while keeping completed trial turns. This sends no chat prompt. Resubmit a failed question yourself if desired. A failed request may already have used allowance. Local model availability is checked again on the next message.

### Return after a brief detour

During a lesson, try `Quick detour. Hello`, then `/back What were we calculating?`. Wayne also recognizes “By the way” as an aside and phrases like “Where did we leave off?” or “Back to the original circuit” as returns. “New topic” starts fresh even when the provider stays the same. Use `/back` when you want an unambiguous return. The original provider receives the resumed question and the paused topic. The intervening exchange stays separate.

The trial keeps one complete topic of up to six exchanges in memory. A brief aside or a switch to small talk can pause it. Return after the first detour reply or one more small-talk exchange. A new substantive topic, an explicit topic reset, `/clear` or leaving the trial discards the pause. A previously transferred conversation cannot be paused this way. If the original provider is unavailable, the selected mode conflicts or the full topic cannot fit, Wayne stops without forwarding it elsewhere.

### Continue a topic across providers

Try these lines inside the trial, one at a time.

```text
/ollama Explain a fictional 8-bit processor in one sentence.
Actually, make it 16-bit. Reply in one sentence.
/codex What is its width now? Reply with just the number.
```

When a manual choice would switch providers on a recognized follow-up, Wayne previews the destination, earlier question and answer pairs for the topic, and your new question. Check the preview for missing corrections and sensitive content. Answer `y` to send it. Enter or `n` cancels the question and preserves the previous context. Persistent provider selections remain in effect.

Approved dialogue can be reused in the destination’s trial context. A later transfer requires new approval. If the topic no longer fits or screening blocks it, restate the question independently. Topic detection is approximate. An unrecognized follow-up can start fresh. Normal chat, saved notes and one-time shares are outside this mechanism.

## Preview routing decisions

Observation starts off. Enter `/routing observe on`, then try `hello`, `Any thoughts?` and `Why?`. After each ordinary reply, Wayne shows the suggested provider and the one that answered. Uncertain choices favor eligible Codex. Recognized follow-ups favor whoever actually answered. The preview assumes both providers are ready and ordinary cloud chat is allowed. It cannot authorize a transfer or check live availability.

The comparison runs locally on the current message and remembers only the last observed task and actual provider. It skips commands, retries, one-time shares and turns with added memory or handoff notes. Clearing chat or switching providers resets follow-up tracking. Use `/routing observe off` to stop and discard that metadata. Normal chat history and saving behavior stay unchanged.

Try `/routing test Any thoughts?` and `/routing private Any thoughts?` in Wayne. The preview assumes both providers are ready. Test mode assumes ordinary chat with cloud enabled and private mode excludes cloud processing. These labels apply only to the example. They do not change your privacy settings or active provider. Neither command includes previous turns. Use `/routing demo` for fixed follow-up, handoff and file-sharing examples.

Diagnostics use local rules. They never contact a model, print your message in the report or add it to chat history. Typed commands can still be visible in terminal scrollback. Use synthetic examples. An explicit preview is shown even if future automatic notices are hidden.

## Check provider setup

Run `.venv/bin/python -m wayne.routing.registry` from the project root. It checks the local Ollama model list and Codex prerequisites without sending a prompt, starting Codex or switching providers. “Configured, connection unverified” means the CLI and a nonempty starter file exist. The model, sign-in, remaining allowance and connection are unverified until checked separately. Use `/provider` inside Wayne to see the active chat provider.

## Ask Wayne to propose a temporary file

In Wayne, try `/propose Show me the file with the addition logic` or `/propose Show me the project overview document`. This is a standalone demo. It supplies the current request, two sample filenames and brief demo descriptions to the selected model, without prior messages, handoffs or saved memories. Ollama uses the installed local chat model. In Codex mode review the request before sending it to OpenAI with the standard configured names and instructions. Use synthetic requests only.

To try a clarification, enter `/propose Read the Falcon file`, then `the ALU source` or `the README`. Wayne handles the selection locally and asks separately before reading. The same flow applies when the model requests clarification. Use `/cancel` or Ctrl+C to cancel. A new topic, command or provider switch ends the pending choice. Only the next nonblank reply is considered. Unrecognized conversation goes to the active chat provider.

Wayne checks the proposed operation and exact target, creates the sample files in a temporary folder, then asks separately before reading one file. Check the proposed target, since a model can misinterpret your intent. Enter `y` to read once or press Enter to cancel. The folder is removed afterward. The terminal displays verified text locally. The proposal and contents stay outside chat, retries, recaps and the simulation-only `/actions` log.

## Try a real read in a temporary folder

Run `.venv/bin/python -m benchmarks.check_workspace` from the project root in a terminal. The demo creates a disposable folder and writes the Falcon sample to an actual file. Review the folder, file and byte count. Enter `y` to read the file once or press Enter to cancel. The demo removes its temporary folder on exit. It accepts no project path and uses neither Ollama nor Codex. Ordinary Wayne chat still uses the simulation below.

## Try a simulated action

Enter `/simulate read Falcon/src/alu.py` in Wayne. The fictional project has two case-sensitive entries, `Falcon/src/alu.py` and `Falcon/README.md`. Both are strings in [fixtures.py](wayne/actions/fixtures.py). An approved read displays the matching sample text. Try `/simulate read Falcon/missing.py` for a missing file. Review the operation, exact target, permission level and one-use scope. Type `y` or `yes` to simulate once. Enter, Ctrl+C or any other answer cancels. Repeat the command to try again.

If the simulated read fails or its result cannot be verified, Wayne withholds the contents. Run the command again and approve a fresh request to retry.

The command runs locally in either provider mode. It never opens the named file or sends the preview or decision to a model. You can also try these direct requests in either chat mode.

- “Wayne, can you read the ALU file in my Falcon project?”
- “Show me Falcon’s README.”
- “Read Falcon/src/alu.py.”

A local parser recognizes these requests. Direct requests such as “delete Falcon/README.md” and “Read Falcon/README.md and delete it” stop locally. Neither operation runs. If Wayne asks which file, repeat the full request with one exact path. Each read requires separate approval. The contents appear only in the terminal, so the model cannot answer follow-ups about them from the simulation alone. Unrecognized phrasing may go to the selected chat provider. Use `/simulate read` for an explicitly local request.

### Review simulated actions

Use `/actions` in either chat mode. Each entry shows local time, operation, exact target, decision and outcome. Only requests that reached the approval prompt appear. The history omits file contents, raw answers and error details. It stays in memory across provider switches and `/clear`. Exit Wayne or use `/actions clear` to discard it. Clearing does not erase text already printed in the terminal.

## Continue after a switch or restart

1. Enter `/handoff` to preview up to three recent user messages, or write a note such as `/handoff Finch uses an 8-bit ALU. Next, test carry.`
2. Confirm to replace the single handoff in local, unencrypted SQLite. The limit is 800 UTF-8 bytes. The automatic Ollama recap stays separate.
3. After switching or restarting, enter `/resume` in the provider you want. Review the note before confirming. Codex receives it with each ordinary request until you clear, switch, exit or reach the handoff history limit. Those actions unload the note but leave the saved copy available.

Only the note carries over. The preview excludes assistant replies and Codex-mode local lookups and one-time shares. Local Ollama messages can contain personal details, so review the preview carefully. A declined save or resume leaves the prior state unchanged.

If a decision changes, write a self-contained replacement such as `/handoff Finch now uses a 9 V supply. Voltage test still pending.` Then run `/resume` and approve it again. Saving alone leaves the old note active. If either provider would drop an exchange since you loaded the note, Wayne unloads it and stops before sending your question. This can happen even if the exchange was unrelated. Wayne holds the unsent question in memory for this provider session. Unloading leaves existing chat replies and the saved copy intact.

### Recover an interrupted question

- Use `/resend` to preview the held question and active note, then confirm to submit with the current context. Declining keeps the question available. You can update the note with `/handoff` and approve it with `/resume` first.
- Use `/discard` to forget the held question. A new chat message, clearing, switching providers or exiting also discards it. The held text does not enter history until submitted.
- `/retry` is separate. It repeats a failed Codex request that may already have reached the server.

## Optional Codex text chat

In the original local terminal, Wayne starts on Ollama. Switching clears the current conversation without saving a recap. Declining keeps the local chat. In Codex mode, the prompt reads `You [Codex]`. The persona, names and current Codex dialogue go to OpenAI using the signed-in Codex allowance. Ordinary requests include up to 12 recent complete exchanges. The serialized dialogue limit is 24 KiB, excluding platform instructions and the persona. Older pairs drop first. Use `/clear` to start fresh and limit context growth. Prior local turns, saved preferences and recaps are excluded from ordinary Codex requests. The Codex model has no file or desktop tools. Local terminal commands are separate. Exiting from Codex skips recap generation. A failed request pauses Codex. Wayne retains completed exchanges in memory while this session stays open.

### Recover a paused Codex chat

- Press Ctrl+C while waiting for an answer to request cancellation. An interrupted request may still consume usage.
- Use `/reconnect` to check the connection and permissions without resending a message. Then ask a new question or use `/retry` to resend the pending ordinary request. You can also use `/retry` directly while paused.
- A failed `/share` needs a new preview and approval. A new request, `/resume`, `/clear`, switching or exiting discards any pending retry.
- If usage is exhausted, save a local `/handoff` before switching to `/provider ollama`. Wayne never automatically replays a prompt on another provider.

This experimental mode requires a locally provisioned `data/codex-starter-id` and a CLI supporting the experimental sampling protocol. The ignored file identifies a dedicated, approved thread containing only a readiness exchange. A fresh clone defaults to Ollama. Do not substitute a project thread. Clearing local context does not erase service records.

### Memory in Codex mode

- `/memories` and `/memory` display saved facts locally. Direct questions like “What’s my favorite color?” and “What am I working on?” use SQLite. Only one current project is stored.
- Recognized statements such as “My favorite color is green” prompt before a new save or change. These exchanges stay out of Codex history. For corrections, repeat the whole statement.
- For a one-off answer using a fact, try `/share 1 Suggest a matching color palette` after checking the ID. Review the preview. Only an affirmative answer sends the selected fact and question. The request excludes earlier chat. Its reply stays out of later prompts. The last request is visible locally via `/context` until replaced or cleared.
- Recognition covers specific phrases. Other text you type in Codex mode, including personal details and casual corrections, can go to OpenAI as regular chat. For private input, switch to Ollama first.

## Data and testing

Wayne may save explicit preferences, corrections, current project information and a generated recap in `data/wayne.db`. The database is local, unencrypted SQLite and excluded from Git. Avoid entering secrets. Recaps are approximate and can contain mistakes. Removing a fact does not erase mentions in the separate recap.

Run `.venv/bin/python -m unittest discover -v` for the full suite. Live tests require Ollama and the configured model. Model outputs can vary. Database tests use temporary storage.
