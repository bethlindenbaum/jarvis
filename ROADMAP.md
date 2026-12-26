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
| 10.14 | Require enforced isolation before enabling personal Codex chat. Add explicit provider switching, visible status and a fresh context on switch. Verify local-only content stays local across follow-ups. |
| 10.15–10.18 | Verify permissions, identity, memory and recovery. Test real multi-turn conversations and compare latency. Simplify workarounds only with regression coverage. |

### Benchmark cases

- Reuse the processor handoff in `test_memory_integration.py`. Distinguish an ALU decision from a planned carry test.
- Check 8-bit addition against computed results. For 127 + 1 expect 128, carry 0, signed overflow 1. For 255 + 1 expect 0, carry 1, signed overflow 0.
- Compare a short greeting, an uncertain preference, ownership recall and a detailed transistor explanation. Track invented experiences and false action reports.
- Investigate a failing sample program, deny an edit, verify no change, then approve a scoped fix and rerun tests.
- Record time to first response, total latency, memory pressure, accuracy, and cost. Keep tasks and permissions comparable.

## Later milestones · proposed order

| Steps | Goal |
| --- | --- |
| 11–13 | Natural conversation and teaching, shared actions and permissions, Codex integration |
| 14–17 | macOS window management, speech, live research and interruptible conversation |
| 18–21 | Project-specific memory, background work, screen awareness and dashboard |
| 22–26 | Gesture input, interactive diagrams, CAD, hardware control and proactive assistance |

### Projects to examine

[Pace](https://github.com/HeyPace/pace) for screen context and coding sessions, [Codex Voice](https://github.com/merlinrabens/codex-voice) for voice and approvals, [JARVIS](https://github.com/dylanleitenberg-tech/JARVIS) for gestures and CAD, and [Home Assistant](https://www.home-assistant.io/voice_control/) for device control. These are references, not installed dependencies.
