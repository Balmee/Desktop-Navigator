# AURA | Checkpoint 4.4E.4 and roadmap to submission

**Current build:** 4.4E.4 · **Last signed-off checkpoint:** 4.4D · **Next decision:** live acceptance of 4.4E.1–4.4E.4

The next step is one Doorman session using the current build. Check whether AURA keeps your inventory separate from a spectated teammate's, recognises upgrades and answers the purchase question you actually asked. Review the new report before signing off the four inventory checkpoints. Ability recognition starts at 4.4E.5.

The two Doorman matches from 25 December 2026 predate these fixes. Both have been replayed offline. **Neither is a live test of 4.4E.4.**

[Next live test](#next-live-test) · [Current evidence](#current-evidence) · [Remaining checkpoints](#remaining-checkpoints) · [Final review](#final-review) · [Decision record](#decision-record)

## Product priorities

1. **Make better purchases.** Recommend one feasible item or a specific amount to save. Account for spendable souls, phase, owned components, player build, enemy purchases and the choices the player names.
2. **Understand the threat.** Use recent enemy and ally builds. Add visible enemy positioning once validated. A missing minimap marker cannot establish that a lane is safe.
3. **Explain how to play the hero.** Connect ability mechanics, cooldowns, upgrades, teammates and play style to the decision. Distinguish what the player can do from what an opponent can do.
4. **Use health as supporting context.** Consider pressure, damage trend and support when advising whether to push or retreat. A precise health reading alone cannot settle that question.

Keep coaching local, read-only and interruptible. Hold **H** while Deadlock is foregrounded and release to submit. No wake phrase is planned. Losing focus must stop capture and invalidate stale replies. Use permitted gameplay, practice or replay material. No game inputs, process-memory access or claims about hidden players. Keep raw recordings private and collection opt-in.

## Next live test

### Launch

Use the current Windows setup, English 1920×1080 HUD, microphone device 1 and local Ollama with `qwen3-vl:8b-instruct`. The current voice path uses Whisper `base.en` and Piper. The inventory profile depends on the HUD layout. Record any change in resolution, scale, language or patch.

From PowerShell in the project root, run the following and return to Deadlock during the five-second delay.

```powershell
Set-Location 'C:\Users\Alber\Documents\UAL\AURA'
Start-Sleep -Seconds 5
.\.venv\Scripts\python.exe tests\run_fast_voice_b.py --microphone 1 --player-hero Doorman --inventory-profile data/perception/board-v3.json --souls --map-shadow --no-vision
```

Expect `AURA Release 4.4E.4 | LIVE coaching` and `Experimental inventory enabled. Tab rows: 12`. Wait for the ready message. Doorman resolves to The Doorman. If using a different hero, change the argument to the hero actually being played.

The souls switch enables the clock too. The HUD and Tab readers still run with general scene vision disabled. Map shadow mode logs tentative regions only. AURA should not give directions based on those logs.

### Test in match order

Use actual opponents and shop options. If a situation never occurs, mark it untested. For each important decision, note the match time, actual balance, inventory, answer and whether it arrived in time. A short note about what you saw is particularly valuable when the report lacks images.

| Situation | Ask or do | What a good result looks like |
|---|---|---|
| First purchase | “What should my first purchase be?” | Names a feasible item or gives a correct saving target for the configured hero. |
| After buying | “Can you see my purchases in the bottom left?” | Lists your items, describes uncertainty and avoids the generic vision disclaimer. |
| Shop obscures the HUD | “Should I buy Mystic Expansion?” | Addresses Mystic Expansion. Requests a missing balance before claiming affordability. |
| Upgrade | “Should I upgrade to Greater Expansion?” | Uses confirmed component credit. Makes any price based on an earlier sighting conditional. Compare with the shop. |
| Budget crosses the price | “Can I afford it now?” | Rechecks the same item against the new balance. A suggestion alone does not establish ownership. |
| Next item | “What else should I buy after that?” | Gives a different conditional next step without assuming the previous purchase happened. |
| Team scoreboard | Hold Tab briefly. Ask “What has everyone bought?” then “What has Ivy bought?” | Separates allies, enemies and self. Reports only supported observations and asks for Tab if evidence has expired. |
| Counter-buy | “How can I counter-buy Ivy?” Then specify weapon or spirit damage. | Explains the relevant threat, changes advice when warranted and respects the budget. |
| Conversational follow-up | Ask about a specific enemy ability. If AURA offers a counter item, answer “Yes.” | Keeps the correct opponent and ability without needing the full question again. |
| Death and spectating | Ask “What do I own?” alive, while spectating and after respawn. Open Tab while dead if possible. | Never imports the watched player's build. Keeps remembered items separate from current observations. Reacquires your own HUD. |
| Sale, upgrade or missed icon | Sell or upgrade an item if sensible. Tell AURA what changed and ask again. | No duplicate, consumed component, stale discount or permanently blocked repurchase. |
| Focus and interruption | Alt-Tab, type H elsewhere, return and ask two quick questions. | No listening or unrelated capture outside Deadlock. Only the current response continues. |

Finish with **Ctrl+C** and retain the new [live report directory](data/validation/fast_coaching_43b/). The historical folder name is still used. Verify that the new `report.json` says `4.4E.4` and has real turns and observations. The following command finds the most recent report without changing it.

```powershell
Get-ChildItem -Path .\data\validation\fast_coaching_43b\*\report.json -File |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1 FullName, LastWriteTime, Length
```

### Sign-off decision for 4.4E.1–4.4E.4

These are recommended acceptance checks. Record **pass**, **fail** or **untested** for each. Use the original live result separately from any corrected replay.

- [ ] **4.4E.1 — Camera state.** Inspect `live.observations[].inventory_view` and `ignored_hud` around shop, death, spectator, Tab, respawn and focus transitions. No untrusted HUD changes the player's build.
- [ ] **4.4E.2 — Ownership.** Compare `live_context.inventory`, equipment and `route.known.owned_items` with the actual inventory. Missing icons, sales and upgrades behave correctly. No repeat of the Tankbuster error.
- [ ] **4.4E.3 — Team builds.** Check roles and the item behind each claimed counter in `route.known.counter_evidence`. No allied item becomes an enemy threat. Refresh Tab after a build change.
- [ ] **4.4E.4 — Purchase dialogue.** Check `raw_transcript`, `resolved_question`, `plan`, recommendations and spoken text. Recalculate prices and shortfalls. A correct calculation can still answer the wrong question.
- [ ] **Whole session.** Review failed, late, interrupted and missing turns, audio drops, focus handling, stutter and player feedback. A playback submission timestamp is not a measurement of the first audible word.

If a critical ownership or affordability error occurs, preserve the turn and nearby frames as a regression case. Correct it and rerun both historical sessions plus the new case. If an important transition never occurred, collect that missing scenario before calling it verified.

## Current evidence

| Checkpoint | Position and limits |
|---|---|
| 4.3 | Voice path signed off for development. Foreground-only H push-to-talk replaced wake calls. Keep interruption, silence and focus tests in later releases. |
| 4.4A–B.5 | Collection, annotation, preprocessing and initial evaluation complete for the supported recordings. Retain Seven and Shiv for late-game builds. Keep their nonstandard health views separate from white-bar validation. |
| 4.4C | Signed off for tactical context. Classical health remains live. The learned C45 reader remains in shadow. Treat 17–23% as uncertain. The revised band was calibrated on the same session and needs an independent check. |
| 4.4D | Signed off for numerical reading and purchase arithmetic. Souls were exact on 117 of 117 accepted examples, with 9 of 126 visible readings withheld and all 14 negative controls rejected. Clock readings were exact on 40 of 40 accepted examples, with 5 of 45 withheld. |
| 4.4E.1–4 | Implemented and checked offline. Live acceptance pending. The 19 selected marker examples are correlated and include supplied Tab and health inputs. They cannot establish general accuracy across heroes and layouts. |

**Current operating assumptions.** Missing items can prevent duplicate advice for up to 180 seconds. Remembered items alone cannot authorise an upgrade discount. Tab evidence lasts up to 30 seconds. The early/mid/late boundaries of 10 and 20 minutes and saving margins of 200/400/800 souls are tuning choices. Revisit them against actual decisions. The last valid phase can bridge a gap of up to 30 seconds within a phase. Never carry an old balance forward as spendable.

### Live evidence versus replay

| Measure | First Doorman live test | Second Doorman live test |
|---|---:|---:|
| Submitted turns | 110 | 87 |
| Successful replies / finished playbacks | 85/91 | 75/77 |
| Standard playback submission, median | 1,664 ms | 1,203 ms |
| Spendable balance available on captured frames | 68.4% | 72.8% |
| Clock and balance available together | 52.9% | 54.6% |
| Structured purchase plans | 4 | 15 |

The matches contained different questions and game states. The second report's 15 plans passed the arithmetic audit, including the change from saving 94 souls to buying Greater Expansion. The recommendation still missed the player's request for the item *after* that upgrade.

The 4.4E.4 offline pass completed **197 transcripts**, checked 33 plans, 20 recommendations and 22 targeted answers, and passed 103 targeted automated tests. Twelve turns needed reconstructed context. The Doorman reports had no raw camera crops. Replay therefore used health availability to reject uncertain HUD evidence. Fresh live footage is needed to evaluate the actual camera markers, speech recognition and timing.

| Evidence | Files |
|---|---|
| Project history | [Checkpoint ledger](docs/checkpoints.md) · [Health comparison](docs/health-shadow.md) · [Equipment notes](docs/equipment.md) |
| First Doorman session | [Original](data/validation/fast_coaching_43b/20261225-225334/report.json) · [4.4E.4 replay](data/validation/fast_coaching_43b/20261225-225334/replay-44e4.json) · [Audit](data/validation/fast_coaching_43b/20261225-225334/audit-44e4.json) |
| Second Doorman session | [Original](data/validation/fast_coaching_43b/20261225-233552/report.json) · [Comparison](data/validation/fast_coaching_43b/20261225-233552/doorman-44d-review.md) · [4.4E.4 replay](data/validation/fast_coaching_43b/20261225-233552/replay-44e4.json) · [Audit](data/validation/fast_coaching_43b/20261225-233552/audit-44e4.json) |
| Perception | [View markers](data/validation/perception/e1/marker-check.json) · [Souls](data/validation/perception/souls-v1.json) · [Clock](data/validation/perception/clock-v1.json) · [Health threshold replay](data/validation/perception/c7/live-20261221-212324-05b376/threshold-review.json) |

To reproduce the offline checks from the project root, use the commands below. The replay needs the local Ollama model and rewrites the derived replay results. Archive previous derived results first if comparing model versions. The original live reports stay separate. A new live session must be reviewed separately because the replay tool currently selects the two historical Doorman sessions.

```powershell
.\.venv\Scripts\python.exe tools\evaluate_views.py
.\.venv\Scripts\python.exe tools\replay_doorman.py --inventory
.\.venv\Scripts\python.exe tools\audit_inventory_replays.py
```

## Remaining checkpoints

### 4.4E.5–4.4E.8 | Abilities, play style and inventory evaluation

| ID | Work to complete | Evidence for sign-off |
|---|---|---|
| **4.4E.5** | Identify ability icons and their owners. Start with The Doorman and a small supported hero set. Label ability and item slots with catalogue IDs, empty, unknown and occluded examples. Compare template matching with a compact PyTorch crop classifier. | Held-out, per-class precision and recall, confusion matrix, coverage and false confident matches. Demonstrate rejection of an unfamiliar icon and prevent enemy abilities being offered as player actions. |
| **4.4E.6** | Separate ready, cooldown, unavailable, locked and unobservable states. Test charge counts and ability upgrades only where the HUD supports them. Clear stale states across death, respawn and focus changes. | Record ready → cast → cooldown → ready sequences. Check every recommendation against the state at delivery. No instruction to use an observed unavailable ability. Withhold exact timers without reliable digits. |
| **4.4E.7** | Combine ability mechanics, hero build, player role, team synergy and counters. Compare damage, utility and survival choices. Explain why a purchase helps now or why saving is better. | Paired scenarios change one factor at a time. Test Call Bell frequency versus range, support versus damage, enemy sustain versus burst and an already-covered threat. Check the reason as well as the selected item. |
| **4.4E.8** | Integrate and evaluate inventory, ability and dialogue changes. Replay both Doorman reports and include the new live cases. Reserve separate recordings for independent evaluation. | Publish slot and readiness metrics, confusion matrices, abstentions and failure examples. No fabricated ownership or readiness in the tested cases. List unsupported heroes, layouts and patches explicitly. |

### 4.4F–4.4H | Visible threats and perception deployment

**4.4F — Player identity, visible entities and minimap.** Compare the configured hero with a visible portrait and handle conflicts. Label a narrow set of visible allies, enemies, Guardians and Walkers across scale, occlusion and combat effects. Benchmark a lightweight detector against simpler methods. Report detection quality, false positives, latency and annotated examples. Demonstrate one useful entity question before expanding coverage.

**Priority extension for enemy placement.** Keep map recognition in shadow until independently verified. Label both orientations, marker overlaps, Tab, deaths, missing icons and map transitions. Measure region, team, identity and marker age separately. If only an area is supported, report only the area. Do not infer hidden movement, exact enemy counts or a safe path from absent markers.

**4.4G — Gameplay-state classification.** Use short temporal windows to distinguish combat, uncertainty, rapid health loss, vulnerability, objective engagement and unavailable views. Compare a small PyTorch classifier with existing event rules. Measure macro-F1, confusion, detection delay and false alarms on separate sessions. Promote a state only when it improves a real decision or adds measured complementary value.

**4.4H — Optimisation and deployment.** Compare classical, learned and hybrid perception on the same held-out inputs. Measure cold start, model-only and end-to-end latency, sustained rate, CPU, GPU, RAM, VRAM and game frametimes while voice and the local model are active. Check CPU fallback, overload and output parity. Freeze supported configurations, weights and thresholds. Select at least one useful trained PyTorch reader with evidence that it improves coaching. Narrow unsupported tasks rather than delay the integrated demonstration.

### 4.5 | Integration and effectiveness

| ID | Deliverable | Acceptance evidence |
|---|---|---|
| **4.5A — Integrated runtime** | One capture source and a shared snapshot with field source, confidence, time, frame, session and reason for unknown values. Resolve explicit user reports, conflicting sensors and expired evidence. Keep expensive scene analysis asynchronous. | A real local PyTorch prediction changes a generated and spoken answer. Trace the same question through contrasting inputs and test stale data at delivery, focus loss, restarts and model failure. |
| **4.5B — Contextual and optional proactive advice** | Rank purchases using current build, threats, timing and ability needs. Keep tactical speech brief. Add opt-in alerts only for validated events, with cooldowns, suppression, priority and an immediate off switch. | Controlled pairs show appropriate changes. Log fired and suppressed alerts, false alarms and usefulness. A user request always takes priority. Keep proactivity off by default until accepted. |
| **4.5C — Live usefulness** | Run a matched pilot across voice-only, classical and learned/hybrid conditions. Start with at least 30 distinct requests across repeated sessions. Include shopping, objective decisions, noisy audio, interruption and missing evidence. | Score timeliness and rate correctness, relevance, feasibility, actionability and brevity from 0–2. Record distraction, whether advice was applied and why. Report misses, deadlines and critical errors. Never infer improvement in win rate from uncontrolled matches. |
| **4.5D — Knowledge and reliability** | Audit the game patch, catalogue, ability owners, item effects, objective mechanics and generated explanations. Exercise offline operation, missing model/database/mic, invalid screen, long sessions and recovery. | No known critical mechanics, privacy or stale-delivery failures in the release suite. Record tested denominators, unresolved limitations and separate automated, model-integrated and human results. |

### 4.6 | Application and release

- [ ] **4.6A — One supported entry point.** Move the stable test-runner workflow into an application with clear listening, capture, processing and speaking status. Include microphone selection, hero/profile configuration, text/debug, voice-only and perception modes, pause, stop, diagnostics and proactive controls. A new user should be able to run and stop the core demo from the documentation.
- [ ] **4.6B — Reproducible release candidate.** Test a clean installation. Record Python, dependency, device, model, database, calibration, patch and dataset versions. Save seeds, manifests, checksums, setup steps, architecture, tests, model cards and licence information. Confirm source control is initialised before relying on tags. Keep working data safe. Exclude secrets, private captures, raw audio and restricted assets from shared code. Prove that a fresh setup can repeat the demo.

### 4.7 | Coursework and submission

- [ ] **4.7A — Report, evidence and demonstration.** Explain the problem, design choices, dataset, direct PyTorch training and inference, local language model, speech, evaluation and limitations. Include unsuccessful experiments and how they changed the design. Record a narrated walkthrough from holding H and capturing a permitted frame to a model prediction, changed recommendation and spoken reply. Show uncertainty or focus loss as well as a successful case. Label replay footage clearly. Trace every number to retained evidence.
- [ ] **4.7B — Final submission.** Check the current official Moodle brief for deadline, report and recording limits, declarations, required tools and packaging. The working handover calls for a single ZIP with a text file linking to code on `git.arts.ac.uk`, a report PDF and an accessible screen recording. Confirm the exact video inclusion or link requirement. Verify marker access, extract and open the ZIP on a clean setup, and archive the exact evaluated revision, weights and results. Publish only the approved revision.

**If time becomes tight**, protect the purchase workflow, foreground-only voice path, one demonstrably useful trained PyTorch model, matched evaluation and submission evidence. Full roster detection, additional resolutions, richer UI, personalisation and broad proactive coverage can follow once the core works reliably.

## Final review

These are recommended repeat checks after integration and again on the release candidate. They complement the checkpoint gates. The first three have the greatest impact on whether a player can trust a purchase.

| Priority | Revisit | Test that would expose a regression |
|---|---|---|
| 1 | **Player identity and inventory continuity** | Recreate Doorman → spectated Calico → Tab → respawn. Compare second-match turns 49 and 68. Hide Tankbuster for a scan as at turn 58, then test a real sale, upgrade and repurchase. Repeat across match and hero changes. |
| 2 | **Counter-buy relevance** | Ask about a named item with the shop obscured, then an enemy or ability, then “Yes” and “What after that?” Replay first-match turns 71–74 and 100–103, plus second-match turns 15–17, 37–41, 46–52 and 62–71. Check the threat, exact option, component credit, timing and explanation independently. |
| 3 | **Patch drift and unsupported mechanics** | Recheck the item tree, actual prices and ability descriptions against the evaluated patch. Verify Walker and Guardian parry constraints, shrine claims and Hotel Guest. Challenge a plausible but wrong explanation even when the purchase passes validation. |
| 4 | **Generalisation** | Use unseen matches, another hero, early and late shops, mixed teams, overlapping markers and a changed HUD scale. Keep all related crops in the same split. Repeated Doorman replays are regression evidence, not an independent test set. |
| 5 | **Time, health and missing evidence** | Reproduce clock jumps near phase boundaries, rapid healing, low HP, disappearing HUD, death and shop transitions. Confirm uncertainty never becomes zero or an unsupported precise timer. Re-evaluate the 17–23% band on new footage. |
| 6 | **Speech, focus and privacy** | Try similar item names, numbers, corrections, team chat, game noise, silence and rapid interruptions. Test H in another app, focus loss while speaking, mic disconnect, restart and local operation with networking disabled. Review saved logs for unrelated personal data. |
| 7 | **Actual benefit and performance** | Measure when the player hears the first word and whether the advice arrives before the decision. Check distraction, repetitive advice and late-game frametime spikes. Compare a warmed-up match with and without AURA under the same settings. |
| 8 | **Release integrity** | On a clean machine or environment, follow the README, load the exact evaluated artefacts, reproduce a result and open every submission link using marker-equivalent access. |

### Proposed targets to measure

These are engineering aims from the roadmap. They are not achieved results or grading guarantees.

| Measure | Target or reporting rule |
|---|---|
| Tactical first audible word | Median ≤1.5 s and p95 ≤2.5 s after the last spoken sample |
| Strategic or shopping first audible word | Median ≤2.5 s and p95 ≤5 s |
| Timely and useful answers | ≥90% of eligible scripted requests. Also report all attempts, misses and exclusions. |
| Critical mechanics | Zero critical errors in the defined suite. Include the suite size. |
| Numeric and health readers | ≥95% exact among accepted critical numbers with coverage reported. Health mean absolute error ≤2 percentage points on valid holdout frames. |
| Runtime load | Aim for a sustained 10 Hz fast HUD path with bounded queues and ≤5% average FPS loss. Report p95/p99 frametimes and 1% lows. |
| Privacy and freshness | No new valid game readings outside foreground Deadlock. No stale speech after a request is cancelled. |

## Decision record

Copy this block into the [checkpoint ledger](docs/checkpoints.md) after each meaningful test. Keep the original reports alongside any derived comparisons.

```text
Checkpoint and decision (accepted / partial / blocked)
Build or revision, patch, hero, HUD, devices, models and enabled sensors
Session folder and test conditions
What changed and the baseline used
Passed / failed / untested cases, including denominators
Critical errors with turn numbers, expected result and observed result
First audible latency, game impact and player feedback where measured
Remaining limits, next action and evidence needed for acceptance
```

This snapshot reflects the numbered development handover, the project checkpoint ledger and the two local Doorman sessions. The current H control and build-first priorities supersede older wake-word and general desktop-assistance plans. Keep this file at the project root for the relative evidence links to work.
