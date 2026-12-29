# Wayne development roadmap

Build a conversational engineering partner that can teach at the requested depth, assist with real projects and interact with the workspace. Keep development incremental and understandable. Prefer existing subscriptions and local tools. Discuss new expenses, software installation and external data sharing first.

## Completed through Step 9

Local chat, configurable personality, provider interface, rolling context, persistent preferences and project facts, corrections, selective retrieval and one saved conversation recap. The Step 9 checkpoint passed 40 tests including live Ollama checks. Known limitations include occasional attribution errors, imperfect summaries and unreliable technical reasoning.

## Step 10 · Intelligence and integration decisions

| Step | Work and decision |
| --- | --- |
| 10.1 | Hardware baseline collected. Compare the installed 4B and 8B models one at a time under a normal workload before considering larger downloads. |
| 10.2 | Verified ChatGPT sign-in and account access through Codex. Check usage at evaluation time. Keep account information outside Git. Subscription access and API billing are separate. |
| 10.3 | Evaluate Dot availability, voice, continuity, approvals and delegation with sample data. Verify whether a supported programmatic interface exists. |
| 10.4 | Evaluate Codex SDK and App Server for project isolation, read-only investigation, streaming, cancellation and edit approval. |
| 10.5 | Study Pace, Codex Voice and gesture-controlled CAD implementations. Review licenses, dependencies and evidence before reuse. |
| 10.6–10.10 | Completed local benchmarks and isolated Codex evaluation. See [comparison and limitations](BENCHMARKS.md). |
| 10.11 | Selected a [hybrid architecture](ARCHITECTURE.md) with manual chat selection, local memory processing and separate project jobs. |
| 10.12 | Separated chat and local memory calls. Tested provider routing and failure handling. Ollama remains the default. |
| 10.13 | Built the experimental Codex adapter. Verified sign-in, multi-turn correction and cancellation with synthetic inputs. Complete tool isolation remains unverified. |
| 10.14 | Added opt-in Codex text sampling with a dedicated readiness thread. Verified fresh contexts, local history exclusion, environment removal and return to Ollama. |
| 10.15 | Added local memory recall and confirmed writes in Codex mode, plus optional one-time sharing. Verified with a temporary SQLite database and simulated Codex. |
| 10.16 | Bounded Codex dialogue and added /handoff and /resume across providers and restarts. Verified a synthetic board handoff live, then cleared it. |
| 10.17 | Added paused chat, explicit retry and reconnect, Ctrl+C cancellation and error categories. Verified interruption and recovery live. Usage limits were simulated. |
| 10.18 | Completed the full suite and live Codex sharing check. See [integration results](BENCHMARKS.md). |
| 10.19 | [OpenJarvis and OpenUltron review](STEP_10_19.md). Keep Wayne independent. Test routing suggestions before enabling any automatic switching. |

## Step 11 · Natural conversation and adaptive teaching

**11.1 complete.** [Baseline results](BENCHMARKS.md) cover 11 requests on each provider using the real terminal. Codex adapted more consistently to confusion, brevity and partially correct reasoning. Both retained the technical topic after “why?”. The personality and provider selection are unchanged.

**11.2 complete.** [Teaching follow-through](BENCHMARKS.md) tested two eight-turn lessons on each provider. Both recovered from a detour. Codex preserved hints and correctly graded the new circuit. Qwen revealed answers and challenged correct reasoning. No runtime settings or personality changes.

**11.3 complete.** [Naturalness results](BENCHMARKS.md) cover 48 live replies. Codex handled humor, pushback and closure well but used Beth in 20 of 24 responses. Qwen invented a preference and one topic change triggered a memory-status response. No personality or runtime changes.

**11.4 complete.** [Style comparison](BENCHMARKS.md) tested two Codex sampling headers. Adopted the ongoing-conversation wording in `personality.CODEX_STYLE`. No hard-coded answers, name counters or Ollama prompt changes. The local Moon issue did not recur live. A controlled mixed reply showed that a false memory claim can suppress an otherwise useful answer.

**11.5 complete.** [Offline comparison](BENCHMARKS.md) preserved short follow-ups but missed technical tasks after casual openings. Keep manual selection. No new feedback on the revised voice yet, so leave it unchanged.

**11.6 complete.** [Handoff tests](BENCHMARKS.md) checked both directions, scope of approval, detours and corrections. Explicit notes preserve the subject. A chat-only correction can expire before the loaded note.

**11.7 complete.** Both providers unload the active handoff and stop before a request would omit an exchange since approval. [Boundary tests](BENCHMARKS.md) cover corrections, declined reloads, byte pressure and local summarization.

**11.8 complete.** [Interruption tests](BENCHMARKS.md) cover review and optional submission of a held question on both providers. Step 11 keeps provider choice manual and handoffs explicit. The conservative stop can interrupt an unrelated detour. Collect Beth's feedback before further voice or routing changes.

## Step 12 · Actions and permissions

**12.1 complete.** [Action proposals](../wayne/actions/proposal.py) model a single read of a fictional project file. A decision applies to the exact proposal in the current simulation once. Denial, replacement and reuse cannot authorize an action. [Tests](../tests/test_actions.py) run with `python3 -m unittest tests.test_actions`. No real files are opened, and neither model can submit an approval.

**12.2 complete.** The [action registry](../wayne/actions/registry.py) defines a single simulated file read. The entry declares the required permission, target validation, simulator and verification check. An unrecognized operation cannot create a proposal. A mismatched simulation result consumes approval and returns an unverified outcome.

**12.3 complete.** [Permission levels](../wayne/actions/permissions.py) classify reads, desktop interaction, modification, execution and deletion. Only a simulated single-file read is eligible. Check permission at proposal and decision time. Only the internal one-use approval event can allow it. Model text, booleans and unknown permissions are rejected.

**12.4 complete.** [Terminal preview](../wayne/actions/terminal.py) supports `/simulate read Falcon/src/alu.py` locally in either chat mode. Each request needs fresh approval. Refusal, interruption or a changed proposal cancels the simulation.

**12.5 complete.** Approved reads show verified contents from [two fictional Falcon files](../wayne/actions/fixtures.py). Missing targets consume approval and return a separate outcome. No disk fallback, model calls or execution of sample code.

**12.6 complete.** Simulation exceptions and failed result checks produce separate outcomes. No partial content or raw diagnostics enter chat. The decision is consumed before dispatch. Tests inject both failures in both terminal modes and verify recovery.

**12.7 complete.** [Approval stress tests](../tests/test_action_stress.py) cover 1,000 mixed events across three sessions, eight concurrent decisions on one preview and a changed target on the same object. The simulation locks pending decisions and dispatches only the recorded target. Terminal tests cover 20 provider round trips with cancellation, denial and conversational agreement. All providers were simulated.

**12.8 complete.** [Simulation history](../wayne/actions/history.py) keeps up to 50 terminal decisions in memory per session. Use `/actions` to review and `/actions clear` to discard. Entries stay outside chat, model requests and SQLite.

**12.9 complete.** [Local request recognition](../wayne/actions/requests.py) maps direct Falcon reads to the same preview and single-use confirmation as `/simulate`. Ambiguous file requests require a new, specific request. Recognition is limited to supported phrases. Neither model receives the simulated file contents.

**12.10 complete.** [Readiness review](ARCHITECTURE.md#step-1210--readiness-review) covers approval, verification, privacy and the gap between fictional and real paths. Recognized unsupported Falcon commands stop locally. Keep real tools disabled.

## Step 13 · Codex integration and automatic provider switching

**13.1 complete.** [Workspace preflight](ARCHITECTURE.md#step-131--workspace-preflight) checks a selected root and relative file metadata in disposable tests. No file reader, cloud sharing or new terminal command is connected.

**13.2 complete.** [Local reader demo](../benchmarks/check_workspace.py) uses a real disposable file. Tests cover denial, changes during reading, link swaps, short reads, size limits, unsupported content and recovery. No chat access or sharing.

**13.3 complete.** [Structured proposals](../wayne/actions/planner.py) through `/propose` support a single approved read from a disposable Falcon workspace. Model responses are untrusted. Validate the schema and target, keep Codex transmission approval separate from local read approval, and never feed contents back into chat automatically.

**13.3.1 complete.** A one-turn local file choice bridges a clarification to the temporary workspace preview. The model receives brief public Falcon descriptions. A selection never counts as approval. No pending choice crosses a topic change, command or provider switch.

**13.4 complete.** [Falcon review](../wayne/actions/review.py) requires separate local read and one-time provider consent. The independent checker tests the suggested carry comparison on every unsigned byte pair. The exercise accepts only the fixed temporary sample. No personal project access or edits.

**13.5.1 complete.** Beth's [routing preferences](../config.py) are recorded and validated. They do not change live dispatch, grant permissions or enable cloud sharing. See [routing decisions](ARCHITECTURE.md#routing-preferences).

**13.5.2 complete.** The [provider registry](../wayne/routing/registry.py) describes current text capabilities, preferred tasks and adapter limits. On-demand checks distinguish a local model installation from a configured, connected or paused Codex session. Live dispatch remains manual.

**13.5.3 complete.** [Eligibility](../wayne/routing/eligibility.py) filters provider snapshots using trusted request labels and conversation permissions. Manual selection cannot override privacy. Results are advisory and do not dispatch requests.

**13.5.4 complete.** [Per-turn ranking](../wayne/routing/ranking.py) uses eligibility, preferences and the last completed turn's task and provider. [Synthetic replay](BENCHMARKS.md#step-1354--context-aware-routing) covers casual openings, topic changes and follow-ups. Suggestions are offline only.

**13.5.5 complete.** [Intent comparison](BENCHMARKS.md#step-1355--intent-classifier-comparison) favors keeping the local classifier experimental. Use the rules for observation. Beth prefers eligible Codex when quality is uncertain. Privacy, explicit overrides and recognized follow-ups still take precedence.

**13.5.6 complete.** [Routing diagnostics](../wayne/routing/diagnostics.py) show the suggested provider, task, rationale and eligibility exclusions. Use `/routing demo`, `/routing test <message>` or `/routing private <message>`. These are standalone offline previews using simulated availability.

**13.5.7 complete.** `/routing observe on` compares offline recommendations with the actual provider after ordinary replies. It assumes both providers are ready and ordinary cloud chat is allowed. No switching, replay, additional requests or raw messages in diagnostics.

**13.5.8 complete.** [Opt-in trial](../wayne/routing/trial.py) runs a separate ordinary chat from Ollama with explicit session approval. Real provider checks, bounded same-provider history, fresh context on switches and no automatic retries. Live synthetic sequence verified Ollama → Codex → Codex → Ollama.

**13.5.9 complete.** [Trial overrides](../README.md#choose-a-provider-inside-the-trial) support persistent provider selection, single-message choices in auto mode and status. Privacy checks and follow-up context requirements remain in force.

**13.5.10 complete.** [Offline stress tests](BENCHMARKS.md#step-13510-routing-trials) cover long chats, rapid switches, privacy checks, interruptions and unavailable providers. Automatic selection stays opt-in.

**13.6 complete for the trial.** [Approved topic transfer](../README.md#continue-a-topic-across-providers) handles recognized follow-ups when the user selects another provider. Preview the complete detected topic and new question. Stop on refusal, restricted content or missing turns. Offline tests cover both directions. A live Ollama → Codex replay returned the corrected 16-bit width after a missed possessive follow-up was fixed.

**13.7 complete for the trial.** [Availability and recovery](../README.md#check-availability-and-recover-inside-the-trial) includes account allowance checks, low-window confirmation, explicit reconnect and consent before a local downgrade. Failed prompts are never replayed.

**13.8 complete.** [Live comparison](BENCHMARKS.md#step-138--live-automatic-trial) used 37 Codex replies in 51 turns. Both teaching conversations lost context after a local detour. Keep automatic routing opt-in.

**13.8.1 complete.** [Interrupted lessons](BENCHMARKS.md#step-1381--interrupted-lessons) resumed correctly in both live tests. One bounded topic stays with its original provider. Automatic routing remains opt-in.

**13.8.2 complete.** [Natural topic changes](BENCHMARKS.md#step-1382--natural-topic-changes) now separate explicit resets and recognize more returns. Keep automatic routing opt-in. The trial still excludes ordinary memory and actions, and indirect references can be missed. Keep manual chat available as work moves to scoped Mac controls in Step 14.

**13.9.1–13.9.10 complete.** [Model discovery, session integration and rollout](STEP_13_9.md) cover all ten decisions. Efficiency is the interactive offer. Cloud chat requires session approval. Intelligence, Private and the original local terminal remain available.

**13.10.1–13.10.10 study complete.** [Agent continuity and tool trials](STEP_13_10.md) verified synthetic resume, saved branching, natural tool selection and temporary project diagnosis. Existing modes are unchanged.

**13.11.1–13.11.10 complete.** [Opt-in native sessions](STEP_13_11.md) support reviewed excerpts and direct resume or fork for unchanged Wayne threads. Identity provenance remains open. Efficiency stays the startup offer.

**13.12.1–13.12.10.** [Streaming and interruption recovery](STEP_13_12.md) cover long replies, Ctrl+C, timing diagnostics and reopening an interrupted Wayne chat.

**14.1 complete.** [Desktop simulator and agreed design](STEP_14_1.md) provide local proposals, one-use approvals, verification and undo. No real desktop authority has been added.

**14.2 complete.** [Local inventory](STEP_14_2.md) of applications, frontmost app and active displays. No real inventory is exposed to a model.

**14.3 complete.** [Real app launcher](STEP_14_3.md) for three approved Mac apps. Launches are local and verified independently.

**14.4 complete.** [Window records and display assignment](STEP_14_4.md) are available on demand in local inventory mode.

**14.5.** [Switch between existing applications and windows](STEP_14_5.md). App switching verified live. Exact windows and minimized restoration require Accessibility.

**14.5.1 complete.** [Additional windows and app-specific capabilities](STEP_14_5_1.md). Follow the [requested window behavior](STEP_14_4.md#requested-behavior-for-subsequent-launcher-and-focus-work) in future focus, launcher and language integration. Explicit new-window requests preserve existing windows, ordinary opens focus an existing window, and running single-window apps come forward with an acknowledgment.

**14.6 complete.** [Move and resize a selected window](STEP_14_6.md) with a geometry preview, verification and undo.

**14.7 complete.** [Local placement phrases](STEP_14_7.md) resolve app names, window numbers and relative displays before the usual approval.

**14.8 complete.** [Local model placement suggestions](STEP_14_8.md) cover additional phrasing and reuse the launcher’s approval, verification and undo.

**14.9** · [Minimize, restore and maximize](STEP_14_9.md) in the Mac launcher.

**14.9.1 complete.** [Stable window numbers, global listing and combined restore and maximize](STEP_14_9.md#step-1491--minimized-windows-and-stable-numbers).

**14.9.2 complete.** [Unified desktop undo](STEP_14_9.md#step-1492--unified-desktop-undo) reverses minimize, restore and placement changes in order.

**14.10** · [Desktop reliability checks](STEP_14_10.md) passed on one physical display. Physical cross-monitor verification remains open.

**15.1 complete.** [Local desktop controls in conversation](STEP_15.md) support one-shot commands and opt-in direct requests alongside ordinary chat.

**Proposed 15.2.** Improve ambiguous request handling and follow-up references while keeping local window details out of cloud chat.

**Tentative 20.1 — deferred hardware check.** Before cross-monitor gesture controls, [verify actual transfers, undo and display disconnection](STEP_14_10.md) with the MacBook and external monitor. Run earlier when hardware is available. This does not block Step 15.


| Step | Planned work |
| --- | --- |
| 13.1–13.4 | Integrate Codex with scoped engineering tasks, action approvals and verification. |
| 13.5 | Add opt-in automatic provider switching. Evaluate each turn in context, including technical follow-ups and topic changes. Preserve manual selection and a local-only mode. |
| 13.6 | Transfer only authorized context across providers. Preserve corrections and test continuity. Keep one-time shares isolated. |
| 13.7 | Handle availability, usage limits and fallback. Never silently send private local requests to the cloud or replay a failed request. |
| 13.8 | Compare quality, continuity, privacy, latency and Codex usage with the Step 11.5 baselines before enabling automatic routing in normal use. |

Provider selection grants no action permissions. Keep explicit consent for each cloud-enabled session and each sensitive transfer.


Codex chat remains text-only and uses an experimental sampling endpoint plus a locally provisioned starter ID. Keep user-visible action permissions separate from dialogue. Use synthetic data and temporary databases for live tests. Context is bounded, handoffs require approval and one-time shares must never enter ordinary dialogue or retries.

### Decisions from the Step 10.19 review

- Step 11.1 keeps provider selection manual. Include short follow-ups that need deep context. Compare routing suggestions offline after establishing conversational quality.
- Steps 12–13 use one permission check for each exact proposed action. Start project access read-only. Verify changes independently.
- Steps 14–17 start with native Mac controls, then push-to-talk and interruptible speech. Measure time to first audio.
- Steps 18–22 separate suggested facts from confirmed ones, preview screen sharing, and require deliberate gesture activation.

### Benchmark cases

- Reuse the processor handoff in `test_memory_integration.py`. Distinguish an ALU decision from a planned carry test.
- Check 8-bit addition against computed results. For 127 + 1 expect 128, carry 0, signed overflow 1. For 255 + 1 expect 0, carry 1, signed overflow 0.
- Compare a short greeting, an uncertain preference, ownership recall and a detailed transistor explanation. Track invented experiences and false action reports.
- Investigate a failing sample program, deny an edit, verify no change, then approve a scoped fix and rerun tests.
- Record time to first response, total latency, memory pressure, accuracy, and cost. Keep tasks and permissions comparable.

## Later milestones · proposed order

| Steps | Goal |
| --- | --- |
| 11–13 | Natural conversation and teaching, shared actions and permissions, Codex integration and automatic provider switching |
| 14–17 | macOS window management, speech, live research and interruptible conversation |
| 18–21 | Project-specific memory, background work, screen awareness and dashboard |
| 22–26 | Gesture input, interactive diagrams, CAD, hardware control and proactive assistance |

### Projects to examine

[Pace](https://github.com/HeyPace/pace) for screen context and coding sessions, [Codex Voice](https://github.com/merlinrabens/codex-voice) for voice and approvals, [JARVIS](https://github.com/dylanleitenberg-tech/JARVIS) for gestures and CAD, and [Home Assistant](https://www.home-assistant.io/voice_control/) for device control. These are references, not installed dependencies.
