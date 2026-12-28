# Step 13.9 · Choosing Wayne’s everyday mode

December 27, 2026 · [Terminal instructions](../README.md#choose-a-session) · [Architecture](ARCHITECTURE.md)

**Decision.** Offer Efficiency on interactive startup, with explicit permission each session. Press Enter to decline and use the original local chat. For a sensitive session, use `python3 main.py --mode private` to avoid any Codex connection. For long design reviews or nuanced conversation, choose Intelligence. Neither experimental model switching nor automatic effort changes are enabled for ordinary chat.

## 13.9.1 · Capabilities

The signed-in client's visible model catalog reported the following. The listed effort range was low, medium, high, xhigh, max and ultra, except the two Luna entries ended at max.

| Model | Listed default effort |
| --- | --- |
| gpt-6.3-astra (selected default) | low |
| gpt-6.2-astra, gpt-6.2-sol, gpt-6.1-terra, gpt-6.1-sol, gpt-6-astra | low |
| gpt-6-sol, gpt-6-luna, gpt-5.6-luna | medium |

Local Ollama listed qwen3:0.6b, qwen3:4b-instruct and qwen3:8b. The configured chat model remains qwen3:4b-instruct. Discovery uses [model/list](https://developers.openai.com/codex/app-server/) and the loopback model inventory. No key, additional subscription, dependency, download or personal project was required. Listing a model does not establish sampling access. Only Astra 6.3 and Luna 6 were sampled.

The installed experimental schema allows model selection on resume. Wayne verifies the returned model and the existing text-only starter. The sample accepts an effort hint but reports no effective effort or per-sample model ID. Faster settings cannot be assumed to consume less subscription allowance.

## 13.9.2 · Six paired probes

One pass each, same greeting, debugging frustration, transistor explanation, two linked ALU questions and a remainder problem. The correct numeric results were 128/0/1, 0/1/0 and 157. All four configurations produced them, acknowledged frustration without advice, and returned a one-sentence switch explanation.

| Configuration | Median seconds | Input tokens | Output tokens |
| --- | ---: | ---: | ---: |
| Astra 6.3 default | 3.20 | 62,960 | 114 |
| Luna 6 requested low | 2.26 | 88,783 | 179 |
| Astra 6.3 requested high | 3.36 | 62,972 | 175 |
| Astra 6.3 requested low | 3.65 | 62,988 | 130 |

Timings cover the sample and isolation checks, excluding connection setup and allowance reads. Luna was faster here, but used more reported input tokens. The tasks did not separate the models on accuracy. They do not establish equal ability on difficult engineering work.

## 13.9.3 · Conversation state

[Conversation](../wayne/routing/conversation.py) owns completed exchanges, the current topic, a bounded pause, transfer status and last usage. The local display log holds up to 50 exchanges across providers. Requests use only the eligible working history. Neither adapter receives the mixed display log. A new session starts empty. The original local chat and standalone Codex chat remain available for compatibility.

A matched run uncovered a failure after a corrected adder example. “Why? Explain in one sentence.” began a new topic and omitted the operands on return. The follow-up detector now recognizes a complete short “Why?” or “Why not?” followed by a formatting instruction. Replays check exact message order as well as the answer. Topic detection remains rule-based and can miss indirect language.

## 13.9.4 · Memory

Recognized favorite and project lookups stay local. Confirm explicit changes locally. In cloud-enabled sessions, `/share ID question` previews a single approved preference or project fact and question. The request excludes chat history. Neither the shared data nor the answer enters later dialogue, display history, retries or recaps. Unrecognized categories, blocked categories, private sessions and local pins cannot share. Local memory handling covers direct queries. Do not assume that every paraphrase is recognized. There is no automatic injection of the personal database or previous conversations.

## 13.9.5 · Selection

Efficiency prefers local Ollama for simple conversational exchanges and Codex for technical, nuanced and uncertain new requests. Intelligence also prefers Codex for greetings. Recognized follow-ups stay with the provider holding the context. Switching on a dependent question requires a preview and approval. Private mode filters out cloud destinations and never opens the Codex client. No trained classifier or extra model call is needed to choose a route.

## 13.9.6 · Actions

[Local services](../wayne/routing/services.py) intercept simulation requests, action history, temporary Falcon proposals, one-turn clarifications and verified reviews. Proposals and reviews use the local adapter in integrated sessions. The original standalone Codex workflow remains available. No permission for desktop control or real project access was added. Tool output and approvals stay outside chat.

## 13.9.7 · Failure handling

The shared loop checks local availability and checks included cloud usage before Codex dispatch. At 10% remaining or below it asks again. A blocked or unavailable provider cannot silently downgrade a substantive new task. A failed prompt is never automatically replayed. Reconnect preserves completed history. A failed one-time share requires new approval. Tests cover outages, rejection, local timeout, recovery and private operation with the local service unavailable.

## 13.9.8 · Controls

Use `--mode efficiency`, `--mode intelligence`, `--mode private` or `--mode local`. Use `/codex <question>` or `/ollama <question>` once in automatic routing, or pin with `/routing codex` or `/routing ollama`. Return with `/routing auto`. Manual control is available inside the two cloud-enabled modes. A separate Balanced mode would duplicate the tested hybrid. A request for Codex chooses the configured Codex model. It does not promise a higher reasoning effort. The tests did not justify another model selector.

## 13.9.9 · Matched conversation

One 11-turn synthetic conversation per policy, 55 replies total. Each used the same prompts, its own answers, a temporary database and the same starter isolation checks. The comparison times include allowance checks, routing and any in-session model reconnections. They exclude initial session setup. The harness adds an allowance check to standalone Codex for comparability. The two-model policy requested Luna low on simple turns and Astra low otherwise. Adaptive requested high on technical or teaching turns and low elsewhere.

| Policy | Codex replies | Total seconds | Median seconds | Codex input / output tokens |
| --- | ---: | ---: | ---: | ---: |
| Intelligence | 11 | 45.90 | 4.20 | 116,666 / 267 |
| Efficiency | 7 | 34.97 | 3.88 | 74,012 / 220 |
| Adaptive Astra effort | 11 | 49.80 | 4.49 | 116,621 / 298 |
| Luna and Astra | 11 | 51.18 | 4.15 | 133,740 / 241 |
| Standalone Codex | 11 | 46.18 | 4.07 | 117,954 / 250 |

All policies answered the two initial adder questions correctly. Standalone Codex retained the whole dialogue and recovered the corrected values after the detour. All four policies using the new session manager initially missed that return. The table preserves those initial results. After the fix, all four passed a focused replay of five turns each, with three relevant pairs present on return. Intelligence took 19.34 seconds, Efficiency 17.16, adaptive 17.81 and two-model 23.12. The full comparison was not rerun after the fix.

Efficiency sometimes sounded generic during casual chat. The first run's time savings include different reply lengths and varying service conditions. There was no blinded naturalness rating or controlled measurement of first-token latency, RAM, dollar cost or subscription percentage consumed. Token counts include platform overhead. Treat call counts as a usage proxy only.

## 13.9.10 · Rollout and rationale

Efficiency avoided four cloud calls in the matched conversation and was also fastest in the focused replay. It keeps the existing Codex preference for uncertainty. Changing cloud models required re-establishing and verifying the session. That overhead outweighed the faster Luna greeting in this test. Keep model and effort experiments out of the normal path until a broader workload shows meaningful benefit. The terminal offers Efficiency, with no default cloud consent. Set `STARTUP_MODE = "local"` to skip the offer. Non-interactive input retains the original behavior unless a mode is explicitly selected.

### Outside evidence

- [Home Assistant](https://www.home-assistant.io/blog/2024/12/04/release-202412/) resolves recognized commands locally before escalating. Its [Speech-to-Phrase results](https://www.home-assistant.io/blog/2025/02/13/voice-chapter-9-speech-to-phrase/) report 150 ms per command for transcription on a Raspberry Pi 5. That supports specialized command handling, not an expectation for open-ended response time.
- [OpenJarvis](https://arxiv.org/abs/2605.17172) reports that simply substituting a local model lost 25–39 percentage points on the studied tasks. Tuning the full system matched or exceeded the cloud baseline on four of eight benchmarks. Wayne's hardware and tasks differ. We evaluated complete conversations and kept local services independent.
- [RouteLLM](https://arxiv.org/abs/2406.18665) reports more than twofold cost reductions in some benchmark settings. That is evidence for testing routing, not a forecast for a subscription or an argument to add a trained router to Wayne today.

### Verification

The final suite passed 291 tests, including live local rolling memory and processor recap checks. Other tests cover private egress, model discovery, model mismatch, rejected transfers, active corrections, preview isolation, reconnect, the five benchmark paths, session clearing and startup. The separate 99 live benchmark replies comprised 94 Codex and five Ollama replies. The main comparison used a temporary database. No benchmark ingested personal chat or saved facts.

### Reproduction

Run the following from the repository root. The first command reads metadata. The three live comparisons spend allowance and stop on low or unavailable allowance information. Raw JSONL stays in ignored `benchmark_results/`.

```sh
.venv/bin/python -m benchmarks.discover_models
.venv/bin/python -m benchmarks.compare_intelligence --live
.venv/bin/python -m benchmarks.session_comparison --live intelligence efficiency adaptive two-model codex
.venv/bin/python -m benchmarks.session_comparison --detour-only --live intelligence efficiency adaptive two-model
.venv/bin/python -m unittest discover
```

For offline comparison summaries, pass `--summary PATH` instead of `--live ...` and retain `--detour-only` for focused runs. The unit suite uses mocked Codex access and two live local Ollama tests.
