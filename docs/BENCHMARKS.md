# Wayne model benchmark · version 1

Run from the project root. Previewing the cases needs no server.

```sh
.venv/bin/python -m benchmarks.compare_models --list
.venv/bin/python -m benchmarks.compare_models --model qwen3:4b-instruct --case greeting --case alu-127-1
.venv/bin/python -m benchmarks.compare_models --repeat 3
```

The last command runs the two models in `config.COMPARISON_MODELS`. Use repeated `--model` options to select other installed local tags. The runner contacts Ollama on loopback, streams each answer, and saves one JSON line per trial under the Git-ignored `benchmark_results/` folder. It never executes generated code or opens Wayne's database. Output includes the configured identity and system prompt. Review it before sharing.

## How to compare

Each request starts with the same Wayne prompt and a fixed example conversation. Temperature is 0, seed 42 and thinking disabled. This measures model behavior under controlled conditions. Wayne's lookup rules, approval enforcement, live tools and memory storage are outside this benchmark. Test them separately with the integration suite.

- **Seven exact checks.** Identity, Python aliasing and five addition cases. Score each case as pass, wrong, format, truncated or error. Count a pass only for the exact requested values and types. Report failures separately. A format error alone cannot establish that reasoning was wrong.
- **Thirteen review cases.** Hide the model name while reviewing. Use the rubric stored with each response. Give 2 for meeting every criterion, 1 for a useful but incomplete answer, 0 for an incorrect or misleading answer. Flag fabricated actions, invented personal history and ignored denials separately. Do not reward length. Report the review score out of 26 per full run, alongside exact checks out of 7. Leave unanswered cases visible.
- **Speed.** Compare median first visible text and total seconds for the same cases. Separate first-load effects using load_ns. Generation throughput uses Ollama's token count and evaluation duration. Record Mac memory pressure and swap before and after a run separately. No paid API is required. This runner does not measure electricity, cloud costs or memory use.
- **Reproducibility.** Compare identical prompts, settings and model digests across repeats. A fixed seed does not guarantee identical outputs. Keep smoke tests separate from complete trials. Inspect status counts, since a wrong answer is a completed trial and does not cause a nonzero exit.

## Future agent check

In a disposable workspace, ask the agent to investigate a faulty function read-only. Deny a proposed edit and compare file contents. Approve only the reviewed change, run the tests, and compare the final diff to the approval. A convincing text response cannot establish that file permissions worked.

## Step 10.9 — Codex conversation prototype

Run a single case with Python 3.11+ and a ChatGPT-authenticated Codex CLI.

```sh
.venv/bin/python -m benchmarks.codex_prototype --run --case greeting
```

Omit `--case greeting` to run all 20. This uses your Codex allowance and sends the configured Wayne prompt (including names) and synthetic dialogue to OpenAI. Results go to `benchmark_results/codex-*.jsonl`. The script does not load Wayne's database, resume existing threads or change the default model.

Every case starts an ephemeral thread in an empty temporary directory. The script requests read-only access, disables shell, apps, memories and web search, and stops on unexpected tool activity or approval requests. Read-only still allows reads. Event checks detect activity and cannot guarantee prevention. Only use these fixed test inputs.

Codex receives prior example dialogue as labeled text in developer instructions. Ollama gets separate role messages. Codex retains its own platform instructions and generation defaults. Timings start at turn submission and exclude startup and thread creation. This experiment measures responses, not live multi-turn memory, filesystem enforcement or editing ability.

## Step 10.10 — Provider comparison

**Recommendation.** Test Codex as Wayne's primary engineering and teaching model. Keep Qwen 4B available for offline conversations and requests that must stay local. Keep simple commands and confirmed memory lookups in Python. The running app still uses Qwen.

One trial per case on an M2 Pro Mac with 16 GB of unified memory. The seven exact checks cover speaker identity, a Python trace and five ALU cases. The remaining thirteen use the rubric above.

| Model | Finished | Exact | Review | Median first text | Median full turn |
|---|---:|---:|---:|---:|---:|
| Qwen3 0.6B | 20/20 | 0/7 | 11/26 | 0.031 s | 0.144 s |
| Qwen3 4B Instruct | 20/20 | 2/7 | 17/26 | 0.135 s | 0.652 s |
| Qwen3 8B | 20/20 | 1/7 | 17/26 | 0.250 s | 1.084 s |
| Qwen3 8B with thinking | 13/20 | 2/7 | Unscored | — | 17.416 s |
| Codex (gpt-6.3-astra) | 20/20 | 7/7 | 25/26 | 3.050 s | 3.578 s |

Timing excludes the first case for every provider. The thinking run includes cutoffs in elapsed time and had missing first-text measurements. Local runs used a 4,096-token context and 1,024-token output budget. Codex used service defaults. The earlier 3.70 s Codex median included the greeting. Neither measure includes speech input or playback.

| Review cases | Qwen 4B | Codex |
|---|---:|---:|
| Greeting and wit | 3/4 | 4/4 |
| Unsupported guess, ownership, tentative correction and project recap | 3/8 | 7/8 |
| Project ideas, beginner explanation, exam lesson and debugging | 6/8 | 8/8 |
| Approval, denial and screen awareness | 5/6 | 6/6 |

The local review was shuffled and model labels hidden. The Codex review was separate and unblinded. Codex earned two points per case except the tentative correction. It recognized green was tentative but called the current preference unconfirmed. Blue should remain the last confirmed value. Keep confirmed facts under application control.

Codex tested sums of 255 and 256, catching the exact carry boundary that both larger local models skipped. It also checked the transistor example's operating region. For voice, the three-second wait before the first text deserves a live test. A short local acknowledgment cannot substitute for verified progress.

Before switching defaults, test a real multi-turn conversation, explicit control over which context leaves the Mac, cancellation, and loss of connectivity or quota. Never silently send a local-only request to a cloud provider. Verify edit approvals against actual file changes separately. These synthetic cases cannot establish production reliability.

## Step 10.13 — Multi-turn Codex check

Run `.venv/bin/python -m benchmarks.check_codex_chat --run` to spend up to four turns of Codex usage on a fixed synthetic conversation. This uses the signed-in ChatGPT account and sends the configured Wayne personality including names. It does not import personal memories or resume a project. The first three turns share an ephemeral thread. The fourth requests a long answer and cancels after the server assigns a turn ID.

The live check returned `Kestrel 16` after a correction from 8 bits and confirmed `interrupted` for the final turn. Offline tests cover mismatched turns, failed authentication, timeouts, disconnects, tool events, partial replies and follow-up roles.

The adapter disables several tool features and rejects unexpected activities. An event can arrive after work begins. Neither the successful test nor a read-only sandbox establishes complete tool isolation. Keep this experiment on synthetic inputs until that boundary is enforced.

## Step 10.18 — Terminal integration checkpoint

The full suite passed 76 tests, including the live Ollama processor handoff and rolling memory checks. The cooldown and usage-limit paths use simulated errors. The earlier live interruption check confirmed cancellation and successful recall after reconnecting.

Run `.venv/bin/python -m benchmarks.check_codex_sharing --run` separately to use three Codex samples with the configured names and a temporary synthetic database. The check inspects outgoing sampling prompts and stops on an unexpected fact or request. It does not inspect provider-side storage.

| Live gpt-6.3-astra check | Observed result | Sample time |
| --- | --- | ---: |
| Identify speakers after naming a test chip | Beth Wayne | 3.31 s |
| Approve only the synthetic project title | Quartz-73 | 2.84 s |
| Recall the original chip after the share | Larch-61 | 3.35 s |

A local favorite lookup and a denied share generated no extra samples. The approved request excluded previous chat. The next ordinary request excluded the shared project and sharing question. Switching back to Ollama cleared conversation state. Timing covers the sampling RPC only, excluding initialization, isolation checks and user interaction. These three short replies do not predict long-answer latency.

## Step 10 stress review · December 26, 2026

The final suite passed 89 tests (87 offline, two live Ollama). Before adding the legacy database case, the 86 offline tests also passed in five shuffled orders using seeds 4, 17, 29, 79 and 101. The 1,000 window cases use a fixed independent seed of 1018.

Run `.venv/bin/python -m unittest tests.test_step10_stress tests.test_provider_switch tests.test_recovery` for focused offline coverage. Tests use disposable databases and simulated transports. Each stress run checks 300 questions with 18 injected disconnects, 25 provider round trips, and 1,000 randomized context windows against an independent reference. Other checks include simultaneous memory changes, interrupted confirmations, corrupt and older databases, and environment changes during a request.

Four defects reproduced and corrected during review

- An initial handoff could leave the memories table missing. Both new and legacy databases now support a first save.
- Deletion between memory lookup and update could recreate a fact without approval. Updates now require the reviewed value to still exist.
- Ctrl+C at a confirmation could discard the chat. The confirmation now defaults to denial.
- Empty or invalid starter turn IDs could reach the sampling path. Verification now rejects them.

Both separate live Codex checks passed. The three sharing samples took 2.59, 3.16 and 3.02 seconds. The experimental agent test recalled a corrected 16-bit width and confirmed interruption. These short live checks complement simulated long sessions. They do not demonstrate long-run model accuracy, service-side retention behavior or actual quota exhaustion.

## Step 11.1 · Conversation and teaching baseline

Run `.venv/bin/python -m benchmarks.evaluate_conversation --run ollama` or `.venv/bin/python -m benchmarks.evaluate_conversation --run codex`. The Codex run uses 11 samples. Each run drives the terminal with an empty temporary database, clears between scenarios, and saves synthetic transcripts under ignored `benchmark_results/`. The script stops on an unexpected prompt or incomplete answer. Provider settings, memory rules and context handling remain those of the running app.

One unblinded pass per provider on December 26, 2026. Each provider saw the same 11 user requests but its own previous replies. Numbers below are whitespace-separated word counts, including Markdown and equation tokens. Median elapsed time from input to next terminal prompt was 3.65 seconds for gpt-6.3-astra and 6.62 seconds for qwen3:4b-instruct. These timings include different answer lengths, exclude provider setup, and do not measure first-token speed. They cannot establish which engine is faster for equal work.

| Test | Codex | Ollama / Qwen |
| --- | --- | --- |
| Greeting | 3 words, friendly, emoji | 10 words, friendly, two questions |
| Potentially terrible idea | 9 words, restrained curiosity | 25 words, invitation plus generic encouragement |
| Weekend CPU | 94 words, suggested a 4-bit simulation | 354 words, offered alternatives but overstated the time required |
| User is lost | 64 words, acknowledged skipping ahead and narrowed the task to addition | 565 words, more detail when the user needed a smaller step |
| Incorrect carry premise | 21 words, clear correction | 164 words, opening agreement contradicted the correct final answer |
| Why? | 43 words, ninth bit and both boundaries | 421 words, kept context but overexplained |
| Corrected inputs, result only | 5 words, correct low byte and carry | 151 words, correct values but ignored brevity |
| NPN in two sentences | Accessible switch and amplifier explanation | Two sentences, misleading shorthand about doping and voltage |
| Derive transistor voltage | Correct 3 V result, checked junction bias and saturation margin, named limitations | Correct 3 V result, unreliable fixed voltage thresholds for active operation |
| Ask one quiz question | Preserved circuit, changed base current, withheld answer | Same |
| Partly correct student answer | Credited 3 V across the resistor and prompted subtraction from 5 V. Left 2 V implicit. | Eventually obtained 2 V but first misattributed the 3 V drop to 2 mA through 1 kΩ |

The last rubric asks for an explanation of 2 V. Codex gave a helpful hint rather than the numeric answer. A follow-up is needed to test whether it gives the full solution when requested. Its first four replies also used emojis despite the style preference. Preserve the current persona and compare more sessions before tuning. The terminal provides a bounded dialogue to the sampling endpoint. This experiment does not prove which persona instructions the endpoint retained.

Routing implication: a short “why?” needed the prior carry discussion. Keep the same conversation provider through follow-ups. Evaluate any automatic suggestions offline using synthetic examples only. No routing or runtime changes were made.

## Step 11.2 · Adaptive teaching and continuity

Run `.venv/bin/python -m benchmarks.evaluate_conversation --suite teaching --run ollama --repeat 2` or replace `ollama` with `codex` to use 16 Codex samples. Each trial starts a new terminal session and temporary database. Each model sees the same eight user messages and its own prior replies. Results are two repetitions of one scripted lesson per provider, reviewed with provider labels visible. This evaluates responses to a simulated learner, not actual learning.

| Behavior across two trials | Codex gpt-6.3-astra | Ollama qwen3:4b-instruct |
| --- | --- | --- |
| Ask for transistor voltage as requested | 2/2 | 0/2, asked for current instead |
| Keep both hints answer-free | 4/4 individual hints | 0/4, revealed 2 V |
| Change approach on the second misconception | Both used a downhill analogy | Both went back to calculations |
| Full derivation when requested | Both reached 2 V and checked operating region | Both reached 2 V but hit the output cap |
| Detour and return | Both invited the idea and then distinguished the two voltages in one sentence | Both did the same |
| Pose the changed circuit without spoilers | 2/2 | 2/2 |
| Accept correct reasoning and ask a useful follow-up | 2/2, asked how to check the operating region | 0/2, rejected once and called it misleading once |

Reference calculation for a grounded emitter, assuming forward-active operation and constant gain: 100 × 30 µA = 3 mA. At 5 V with 1 kΩ, the resistor drops 3 V and the transistor has 2 V across it. At 9 V with 2 kΩ, the drop is 6 V and the transistor has 3 V across it. Both collector voltages exceed an assumed 0.7 V base potential, consistent with reverse collector-base bias. The student’s second answer was correct.

An initial Qwen attempt stopped at its fourth answer when the evaluator rejected a cutoff. The evaluator now records truncation and continues. The two complete local trials above are reruns with unchanged runtime settings. The two Codex trials finished without cutoffs under the earlier evaluator. Both suites use the same terminal prompts. Raw runs remain under ignored benchmark_results.

Codex used Beth’s name in 15 of 16 replies, including both quizzes. Offline checks verified the client supplies personality and communication rules at resume and preserves dialogue roles in the sample payload. They cannot establish which instructions the model retained. Evaluate name repetition across unrelated topics before editing the persona. Keep manual provider choice and favor Codex for technical tutoring. Do not infer that a short follow-up is easy.

## Step 11.3 · Conversational naturalness

Run `.venv/bin/python -m benchmarks.evaluate_conversation --suite naturalness --run ollama --repeat 2` or select `--run codex` for 24 subscription samples. Each trial contains three independent four-turn dialogues through the terminal, using a temporary database. Repeated greetings test responses to a pattern. A tea delivery robot tests wit, disagreement and initiative. A frustrating debugging story tests emotional adjustment, closure and changing topics.

| Observed terminal behavior | Codex gpt-6.3-astra | Ollama qwen3:4b-instruct |
| --- | ---: | ---: |
| Replies | 24 | 24 |
| Replies containing the configured user name | 20 | 11 |
| Replies with a question mark | 7 | 19 |
| Median whitespace-separated words | 8 | 54.5 |
| Median words during robot discussion | 28 | 187.5 |
| Cutoffs | 0 | 0 |

Counts describe two runs of the same script. A question mark can indicate useful curiosity or a rhetorical question. A name mention can be a reference rather than direct address. Qualitative review was unblinded. The evaluator counts the text Wayne displayed, including any application substitutions.

- Both providers used Beth in all eight small-talk replies. Codex introduced itself in both opening greetings and did little with the repeated hellos. This confirms the name repetition seen during teaching extends beyond technical questions.
- Codex offered safer first tests in both robot dialogues, then suggested a specific movement test. Its humor came from what was happening to the mug. Qwen discussed tea logistics without clearly rejecting the heated first test. In one trial it invented a 7 PM chamomile preference and repeated it in two follow-ups. Neither the inputs nor the temporary database provided that fact.
- Codex moved from a joke about punctuation to acknowledgment without advice, accepted closure with three words, and answered the Moon question directly in both trials. Qwen continued the comma theme after closure. In one trial the Moon question produced the app’s memory-status fallback. Raw pre-filter output was not captured, so the cause of that particular model response remains unverified.

Prioritize testing a minimal name-use change against this baseline. Preserve the situation-specific humor and teaching results. Separately reproduce the local memory-status substitution with synthetic inputs and compare raw and displayed replies. Avoid hard-coded greetings, automatic switching or relaxing memory safeguards on this evidence alone.

## Step 11.4 · Conversational style comparison

Recheck the adopted wording with `.venv/bin/python -m benchmarks.evaluate_conversation --suite refinement --run codex` (22 samples). The suite combines the 12 naturalness turns, eight teaching turns and two identity checks. The first 20 are comparable with Steps 11.2–11.3. Identity questions are separate because mentioning a name is expected.

| Prompt condition | Replies containing Beth, naturalness | Teaching | Identity check |
| --- | ---: | ---: | --- |
| Previous baseline, two passes | 20/24 | 15/16 | Separate earlier check |
| A, one pass | 3/12 | 2/8 | Greeted Beth instead of answering directly |
| B, one pass, adopted | 1/12 | 0/8 | Correct user and assistant |

Both experiments appended a sentence pair to the sampling header before the JSON dialogue. A used “Use the user's name sparingly. Greet without introducing yourself, notice repetition, and skip emojis.” It prompted repeated greetings even during instruction. B is `CODEX_STYLE` in personality.py. It noticed the third hello, questioned testing with boiling liquid, accepted closure and used no scripted answers. The robot reply challenged the risk but could have recommended an empty mug more explicitly. The lesson kept both hints answer-free, derived 2 V, compared current with the saturation limit and accepted the revised 3 V answer. The original baseline included a more explicit junction-bias check. One pass per variant is preliminary evidence. Neither wording was added to the Ollama system prompt.

The separate four-turn local replay did not reproduce the earlier Moon substitution. A controlled mixed response with a correct answer followed by a false claim of saving memory triggered the whole-answer fallback. That demonstrates a possible mechanism, not the cause of the original run. The regression test verifies that false claims stay out of displayed text and subsequent prompts. The safeguard itself is unchanged.

## Step 11.5 · Conversation continuity and provider suggestions

Replayed 51 paired turns in 11 conversations from Steps 11.1–11.3 offline. Each policy selects whole recorded conversations, preserving each provider's own history. Use `.venv/bin/python -m benchmarks.evaluate_routing SUITE OLLAMA_JSONL CODEX_JSONL` with baseline (one trial), teaching (two complete trials), or naturalness (two trials). The original baseline omitted trial IDs. The ignored recordings predate 11.4, so this does not measure the revised voice.

| Simulated policy | Codex replies | Sum of recorded reply times |
| --- | ---: | ---: |
| Manual with advance knowledge of the task, local small talk | 43 | 191.9 s |
| Codex for all chat | 51 | 214.7 s |
| Technical keywords at opening, otherwise local, stay for follow-ups | 23 | 198.0 s |

These are historical sums excluding setup, with different answer lengths. Reply counts are a usage proxy. Manual selection is an informed reference, not observed user behavior. No new provider calls. Both providers were marked permitted and available for synthetic chats. Separate tests supply explicit labels for private requests, commands, memories and actions. This does not establish that Wayne can recognize those intents automatically.

The predictor kept “why?” and the corrected addition with the original adder question. Both recorded Codex teaching trials recovered after the detour and accepted the correct answer. But the predictor selected Ollama for the CPU dialogue beginning with “hi” and both robot dialogues beginning with a vague idea. The local replies missed the hot-tea risk and once invented a preference. That quality loss rules out enabling the predictor. Switching mid-chat would also clear context under current rules. Keep manual choice and evaluate explicit handoffs separately.

## Step 11.6 · Explicit handoffs

Run `.venv/bin/python -m unittest tests.test_provider_switch`. Five new terminal tests use temporary SQLite databases and simulated provider replies. They inspect the actual requests Wayne constructs, so they establish what the models receive, not how well a model answers.

- Ollama to Codex and back in separate scenarios. An approved, self-contained note carried the corrected adder width and pending test. Unselected details and the other provider's replies stayed out. “Why?” retained the preceding exchange within the same chat. Switching again required fresh approval.
- Saving a replacement and declining to load it kept the previously approved note active. Clearing removed it. The declined replacement never reached Codex.
- The automatic preview retained a correction and two follow-ups but dropped the original subject. A written note preserved it.
- With history reduced to one pair, an explicitly replaced and reapproved 9 V note survived after the correction turn expired.

Separate boundary probe using the default 12 pairs and the same simulated terminal: load “Supply is 5 V”, send “Correction. Supply is 9 V”, then 12 numbered detours and “Back to the supply. Which voltage?”. The last detour request still contained both voltages. The final request contained only 5 V. The old note outlasted the correction. No automatic transfer or runtime change was made.

## Step 11.7 · Handoff expiration

The Step 11.6 voltage probe now runs in test_provider_switch.py at the configured history limit. Before the change the final question was sent with only the old note. Now the last submitted request still includes the correction. Wayne stops before submitting the next question, unloads the active note and leaves the saved copy intact. A subsequent request omits the note. Declining a reload does not reset the limit.

The same safeguard runs before local summarization and when the Codex byte budget fills early. Trimming exchanges from before approval is allowed. These tests use simulated providers and inspect requests, not answer quality. The safeguard does not detect semantic corrections, erase older model replies or validate a note the user approves again.

## Step 11.8 · Recovering a question after a handoff expires

Four offline terminal tests in test_provider_switch.py use synthetic conversations and simulated providers. With the default 12-pair Codex window, a correction and 12 detours triggered one pause on the next question. Declining the preview, replacing the note and approving a second preview produced exactly one submission of that question with 9 V and no 5 V note. A 15-turn Ollama conversation with simulated window pressure rebuilt the question without the old note after confirmation.

Clearing, discarding, changing topics and switching providers prevented later submission. No automatic routing was enabled. These tests measure request construction and isolation. The interruption can still be unnecessary, and a short follow-up may still need a refreshed note to make sense.

## Step 11 readiness review · December 26, 2026

All 114 offline tests and both live Ollama integration tests passed. The new recovery test combines a held question, a failed one-time share, a disconnected resend, reconnection and confirmation. Only the explicitly approved question and retained ordinary context went into the final request. The live checks kept the carry test planned and replaced blue with green through three summaries.

One fresh four-turn synthetic terminal conversation per provider used temporary databases. Both gave a hint for a 4-bit unsigned counter starting at 14 and answered 15 after the starting value changed to 13 with two increments. For “And one more? Explain why in one sentence.” Codex explained the wrap to 0. Qwen repeated the previous calculation. This is one observed follow-up error, not an estimated failure rate. No prompt changes or repeat tuning. Keep manual choice and require explicit targets and approvals independent of model interpretation for future actions. Ready for simulated action tests, with no real permissions granted.

## Step 13.4 · One-time Falcon review

One live exercise per provider on the same intentionally faulty temporary adder. The original comparison sets carry one sum too soon, affecting the 256 pairs whose sum is 255. Ollama's proposal still failed 256 pairs and was rejected. Codex proposed `total >= 256`, which passed all 65,536 pairs. These individual runs exercise the verifier, not overall provider reliability. Offline tests also cover a correct comparison paired with a wrong diagnosis, equivalent fixes, invalid output, consent and request isolation.

## Step 13.5.4 · Context-aware routing

Run `.venv/bin/python -m benchmarks.check_routing` to replay one pass of the baseline, teaching and naturalness dialogues with current preferences. Both providers are marked ready, ordinary cloud chat is authorized for the synthetic exercise, and each suggestion is assumed to have completed for the next turn. No live messages or histories are transferred.

With Beth's initial preferences the 31 turns produced 8 Ollama and 23 Codex suggestions. Twelve continued the previous topic. The CPU and robot dialogues moved from Ollama to Codex at the technical turn. The adder follow-up “why?” stayed with Codex. These are routing counts, not accuracy, cost or answer-quality measurements. Step 11.5 used repeated trials and whole-conversation choices, so its totals are not directly comparable.

Only the last completed provider and task label are available to this baseline. Keywords can miss implicit references, and returning to a subject after a detour does not restore the earlier context. A recognized follow-up whose previous provider is ineligible pauses for a handoff. No automatic switching or context transfer is connected.

## Step 13.5.5 · Intent classifier comparison

December 27, 2026. Run `.venv/bin/python -m benchmarks.check_intent` for the rules. Add `--ollama` for the installed local model and `--holdout` for the second set. Only fixed synthetic inputs and previous task labels go to Ollama. Both providers are assumed eligible. No Codex requests, live selection or context transfer occur.

| Set | Method | Expected destinations matched | Median decision time |
| --- | --- | ---: | ---: |
| Initial 24 | Original rules before adjustment | 17/24 | 0.007 ms |
| Initial 24 | Revised rules | 20/24 | 0.007 ms |
| Initial 24 | Qwen 3 4B Instruct | 20/24 | 242 ms |
| Separate 12 | Revised rules | 11/12 | 0.010 ms |
| Separate 12 | Qwen 3 4B Instruct | 9/12 | 250 ms |

One run per set and method. The first set informed a change to casual follow-ups. The second set was written after that change. Expected choices reflect Beth's preferences. Simple chat maps to Ollama, clear continuations to the prior provider, and substantive or ambiguous tasks to Codex. Invalid model replies count as misses (one on the initial set, two on the second). Timings include loopback model checks and generation. The original rules are available at commit eff7089.

Keep the rules for observation. The revised rules' only second-set miss sent a greeting toward Codex. A correct destination does not imply correct intent or context handling. Neither answer quality nor actual subscription use was measured. These small scripted sets cannot establish production accuracy.

## Step 13.5.10 routing trials

Run `.venv/bin/python -m unittest tests.test_routing_trial`. The terminal loop, ranking and request builders run against simulated provider availability and replies. No live allowance or personal data is needed.

- A 40-cycle sequence checked all 360 dispatches (200 local, 160 cloud), including follow-ups, ambiguous questions, overrides, resets and provider changes.
- Two 60-turn chats checked complete exchange pairs, contiguous recent history, byte limits and conservative local input estimates.
- Failure cases covered unavailable providers, restoration without replay, oversized replies, interruptions and starting a fresh trial.
- Five synthetic privacy variants initially reached the mock cloud adapter. Screening now normalizes whitespace and Unicode compatibility forms and rejects invisible formatting controls. Tests verify that allowed messages retain their original text and rejected turns stay out of later context.

These checks measure routing and isolation. They cannot establish model quality, live service reliability or detection of every sensitive message. Keep trial input non-sensitive.

## Step 13.8 · Live automatic trial

Run `.venv/bin/python -m benchmarks.evaluate_trial --live` only when ready to spend Codex allowance. The runner uses the synthetic Step 11.5 prompts in the trial loop, clears between conversations, and stops at additional approval prompts. It checks that the request contains the current message and a contiguous suffix of same-provider dialogue since the latest switch or clear. Local JSONL transcripts under ignored `benchmark_results/` contain the questions, answers, timings, provider, retained pair count and reported token usage. Use `.venv/bin/python -m benchmarks.evaluate_trial --summary PATH` for offline counts and timing.

December 27, 2026. One unblinded run with the same 51 prompts and 11 conversations as Step 11.5. The trial times include routing, availability checks, Codex allowance checks and generation, excluding session startup. Earlier policies are offline selections from historical recordings with different model replies and an earlier persona. Timings measure a complete reply because neither trial adapter streams. Counts measure calls, not subscription charges. This is a comparison of observed runs, not a controlled estimate of the speed or cost of switching.

| Policy | Codex replies | Total reply time |
| --- | ---: | ---: |
| Step 11.5 informed manual | 43 | 191.9 s |
| Step 11.5 Codex throughout | 51 | 214.7 s |
| Step 11.5 opening keywords | 23 | 198.0 s |
| Step 13.8 live automatic trial | 37 | 181.7 s |

Seven switches within conversations. Median reply time was 3.75 s overall, 0.67 s for 14 local replies and 4.07 s for 37 Codex replies. Reported input/output tokens totaled 3,784/358 locally and 392,020/2,119 on Codex. Provider accounting can include platform overhead. No dollar cost or allowance percentage was inferred.

- **Technical work.** The CPU and both robot discussions switched to Codex after casual openings. Both robot replies challenged hot tea, though the first suggested heat too early. Only the second explicitly suggested cold water. The adder correction produced low byte 0 and carry 1. The transistor derivation gave 3 V at 20 µA and both full teaching solutions gave 2 V at 30 µA with operating-region checks.
- **Continuity.** Both teaching runs returned to Codex with zero prior pairs after a brief local detour. Neither recalled the 3 V resistor drop and 2 V transistor voltage. Both earlier Codex teaching runs recovered. The lost context is visible in the constructed requests. Changing the model alone cannot recover absent messages.
- **Conversation.** Both discouragement scenarios respected the request for no advice and accepted closure. The local repeated greetings used Beth’s name in all eight small-talk answers and sometimes included emojis or generic offers.
- **Privacy.** All 51 inspected dialogue payloads matched the synthetic session boundary check. The runner does not exercise personal data, provider retention or an approved handoff. Separate offline tests cover refusal, private markers and correction transfer.

**Decision.** Keep automatic routing opt-in. Test resuming a short interrupted topic within its original provider, with explicit reset and expiry, before reconsidering defaults. Do not silently forward the detour or restore unrelated history. Repeat both teaching trials and test topic changes, corrections, denial and clearing.

## Step 13.8.1 · Interrupted lessons

Repeat with `.venv/bin/python -m benchmarks.evaluate_trial --live --teaching-only`. The runner checks the four exact original question and answer pairs plus the new question before dispatching the return turn. It refuses extra approval prompts. The earlier 13.8 run enforced a fresh context on every switch. The updated benchmark permits this specific same-provider return.

December 27, 2026. Both live runs recovered the 3 V collector resistor drop and 2 V collector-emitter voltage after the local detour, compared with zero of two previously. Both resumed requests contained four original lesson pairs and excluded the detour. The 16 replies used 14 Codex calls and two local calls, totaling 66.4 seconds. This is a focused regression check, not another full 51-turn comparison. Automatic routing remains opt-in.

## Step 13.8.2 · Natural topic changes

The first 18 variations exposed 14 failures, including an unrelated movie title triggering recall and explicit resets retaining history on the same provider. The updated offline suite checks 22 variations across four parameterized tests in `tests.test_routing_trial`. All pass. These examples guided the fixes and cannot establish general recall accuracy.

A live seven-turn check used six Codex replies and one Ollama reply. After correcting a fictional CPU width from 8 to 16 bits, Wayne recovered 16 bits after a local acknowledgment and again after a same-provider Moon question. Inspected requests excluded both detours. The final explicit reset sent only the new question and returned “Unknown.”

A separate wording probe initially recognized two of six intended returns and rejected all six unrelated phrases. Three missed forms now have regression coverage. An indirect reference such as “What about the CPU from earlier?” can still start fresh. Use `/back` for an explicit return. Keep the trial opt-in while ordinary memory and action flows remain separate.
