# AURA checkpoint log

## 4.3B.1 | 15 December 2026 | Provisional

Windows, Python 3.11.9, no Git metadata in this checkout. Hypothesis: base.en lowers transcription time without losing intent. Two December 8 fast_coaching_43b reports selected base.en but completed zero utterances.

Changed src/aura/voice/speech_transcription.py and tests/run_fast_voice_b.py to share the default, report the resolved model only for speech, support disabled capture and recheck the deadline and observation epoch before playback. Added the synthetic benchmark and README instructions.

Run with .venv\Scripts\python from the root. Evidence paths relative to data/validation.

- tests/test_acoustic_gate.py passed 3 tests.
- tests/run_fast_voice_b.py --text --text-only --no-capture --no-warmup answered "What can you see?" with no visibility claim and zero observations (fast_coaching_43b/20261215-230728/report.json). This bypassed LLM generation.
- tests/benchmark_synthetic_voice.py used six identical Piper clips per model after one warmup, CPU int8. Median 305.4 ms base.en vs 921.8 ms small.en. Manual review found intent preserved on 6/6 vs 5/6. Both rendered sixteen hundred as 1600, counted as a word error. Small transcribed the parry question as "An Opalia Walker." See synthetic_voice/1797376061505179900/report.json. Clips regenerated each run.

Keep base.en provisionally. Repeat with real speech via tests/benchmark_voice_b.py --microphone 1 --models models/whisper/base.en models/whisper/small.en and both README modes before 4.3B.2. Compare wake misses, intent, latency and playback failures. Playback submission does not measure audible onset. Superseded requests can still disappear before reporting. Playback interruption and live HUD continuity remain untested.

## 4.3B.2 | Hold H replaces planned wake word

The fast voice B runner now uses Windows H press/release with Silero speech filtering. No wake model required. Prior wake experiments remain separate. H now requires foreground Deadlock even with capture disabled and does not consume game input. Pressing H interrupts current speech. Use Ctrl+C to exit.

Five simulated tests passed including outside-game presses and mid-recording focus loss via .venv\Scripts\python tests/test_push_to_talk.py (idle, silent tap, pause). Synthetic integration report data/validation/fast_coaching_43b/20261215-231325/report.json used simulated H and Piper input, real Silero and base.en, no capture or playback. "What can you see?" reached observation status directly. Physical H, microphone startup latency, playback interruption and game focus remain to validate.

## 16 December 2026 | Live 4.3B.2 / 4.3B.3 review

Source: data/validation/fast_coaching_43b/20261216-163221/report.json. Turn numbers include warmup questions and retries.
- 4.3B.2 provisional. Hold H, base.en, capture enabled. 36 completed utterances, two listener rejections, zero dropped blocks or stream errors. Physical focus behaviour and clipping need user confirmation.
- 4.3B.3 failed. 28/36 marked successful, five fallback notices submitted, one stale/interrupted skip (33), two read timeouts (1, 34). No independent audible onset measurement.
- STT n=36, median 273 ms, p95 297 ms. Capture completion to playback submission including fallbacks n=33, median 1610 ms, p95 1897 ms. Inclusive interpolated percentiles.
- Wrong Mid Boss answers (9-10), zero-soul purchase (17), counter transcription errors (11, 13-14), urgent timeout after interruption (34). Retest after fixes. HUD values lack manual ground truth.

## 16 December 2026 | 4.3B.2 accepted, 4.3B.3A-F ready for live retest

Owner confirmed push-to-talk, speech, interruption, health, performance and experience passed in the original live run. These are subjective checks. No measured FPS comparison or independent HUD labels were supplied.

Hypothesis: correcting specific ASR errors, narrowing evidence and isolating each request will resolve the observed failures without replacing the fast local model.

- A. voice/conversation.py applies limited catalogue-checked counter aliases and buy phrase repairs. Raw and corrected transcripts are retained. No Whisper retraining.
- B. knowledge/fast_routing.py and fast_coach.py retrieve a reviewed Mid Boss definition, separate base ability evidence and use configured identity for status.
- C. conversation.py, matchup.py and fast_coach.py handle zero/no souls, spoken sixteen hundred, explicit ownership and enemy roles. Resistance debuffs no longer count as defensive resistance gains.
- D. Mechanical replies have 28 words of headroom against a 22-word target. Keep hard ownership guards. Unknown purchases prompt clarification. tactical_context.py recognizes moving away from threats.
- E. voice/turn_manager.py and tests/run_fast_voice_b.py use one reasoning worker, one pending request, immutable IDs, isolated drafts and delivery-only commits. Interrupting cancels delivery, not an in-flight Ollama call. Emergency fallback after 1 second from capture completion. Submission deadlines 2.5 seconds tactical/urgent and 5 seconds standard. These engineering defaults need live confirmation.
- F. voice/push_to_talk.py and speech_listener.py record the last VAD-positive block processing time, an estimate. The live report adds outcomes, class summaries, queue, STT and playback timings. Playback submission is not audible onset. Rejected captures and audio drops are separate from submitted turns.

Windows Python 3.11.9, local qwen3-vl:8b-instruct, local SQLite and reviewed corpus. Reproduction from project root in PowerShell:

```powershell
$env:PYTHONPATH="tests;src"
.venv\Scripts\python -m unittest test_voice_43b3 test_voice_pipeline_43b3 test_push_to_talk test_acoustic_gate test_constraints test_context_evidence test_counter_routing test_mechanics_guard test_tactical_context
.venv\Scripts\python tests/replay_43b3.py data/validation/fast_coaching_43b/20261216-163221/report.json
.venv\Scripts\python tests/run_fast_voice_b.py --microphone 1 --player-hero Infernus --hz 10 --no-vision
```

52 targeted tests passed, including simulated focus loss, stalled inference, interruption, timeout, playback failure and a synthetic Piper/Silero/base.en round trip with mocked audio devices. PyTorch and Silero emitted deprecation warnings.

Final sequential text replay data/validation/replay_43b3/20261216-164736/report.json produced 36/36 displayed results, one clarification, zero generic failure notices, zero deadlines. Median 312 ms, inclusive p95 536 ms from text submission through response polling. Uses saved transcripts and HUD context with approximate fact expiry, no real STT, audio output, game load or overlapping input. This cannot establish live delivery rate or factual accuracy. Item explanations and follow-ups remain limited by available evidence, generated prose and short fact expiry. Current game patch unverified.

Decision: keep changes provisionally. Repeat the mixed quiet/noisy live set with interruptions and check actual playback, timing, expiry, budget and ownership before accepting 4.3B.3. Keep 4.4 pending.

## 16 December 2026 | 4.3B.3G | Implemented, live confirmation pending

Second live report fast_coaching_43b/20261216-170748 had 29 played and two superseded. Two health questions were routed to generated advice. The replay hypothesis was that narrow speech corrections and longer dialogue memory could fix this without extending sensor freshness.

Changes in voice/conversation.py, knowledge/context_evidence.py, matchup.py, tactical_context.py and fast_coach.py cover health and Victor aliases, selected unsupported observation claims, reported purchase recall, opponent follow-ups, airborne stun priority within budget and misleading damage-reduction explanations. User-reported opponent and ownership windows are now 90 and 120 seconds. HUD and souls remain 1 and 5 seconds. tests/replay_43b3.py excludes source interruptions from committed history. tests/test_voice_43b3.py adds seven regression tests. Same suite as above passed 59/59.

Sequential local Ollama text replay from both source reports using tests/replay_43b3.py. All paths below relative to data/validation. On 20261216:
- fast_coaching_43b/20261216-163221 to replay_43b3/20261216-171738: 35 displayed, one source skip, one clarification. Median/p95 336/664 ms across 36.
- fast_coaching_43b/20261216-170748 to replay_43b3/20261216-171752: 29 displayed, two source interruptions, one survival fallback. Median/p95 266/648.5 ms across 31.

No deadlines or generic notices. Health aliases returned 91% and 47%, counter-victal resolved to Victor, Knockdown selected for flying, reported Healbane retained and Toxic Bullets recommended for Abrams. This checks saved text and HUD values, not fresh recognition, actual playback, overlapping inference or independent game truth. Generated explanations remain partially validated. Run eight focused live questions before 4.3 sign-off.

## 16 December 2026 | Release 4.3 signed off for development

The final live run 20261216-173855 produced eight played responses and one superseded response. Actual low-health decision was at 29%, and the follow-up came after 12 seconds. The transcript "I've already built Healbane. What items do I own?" exposed the final ownership gap.

Updated voice/conversation.py to handle built, picked up, sold, multiple items and inventory questions using only explicitly reported catalogue items. Standalone updates bypass generation. tests/test_voice_43b3.py simulates 35 and 40 seconds after reporting ownership, plus 16 seconds since naming Abrams. Both retained the opponent and excluded Healbane. Existing expiry tests passed. Same nine targeted suites above, 62/62 passed.

Reproduced using tests/replay_43b3.py with each fast_coaching_43b report. Local text replays under data/validation/replay_43b3, date 20261216.

| Original | Replay | Turns | Displayed | Source interruptions/skips | Median / p95 ms |
|---|---|---:|---:|---:|---|
| 163221 | 174105 | 36 | 35 | 1 | 329 / 660 |
| 170748 | 174120 | 31 | 29 | 2 | 281 / 641 |
| 173855 | 174132 | 9 | 8 | 1 | 469 / 619 |

All 76 generated results passed runtime success, explicit budget and known ownership checks. 72 eligible displays include one clarification and one survival fallback. Latest turns 7-9 recalled Healbane, resolved Abrams and selected Toxic Bullets. Replays cannot establish live speech accuracy or simultaneous cancellation. Keep the live 40-second follow-up and sub-20% decision as checks for the next integration run. Generated prose remains partly verified. No release publication or Git tag.

## 4.4A | Environment and dataset tooling | In progress

Python 3.11.9 on Windows. The voice runtime remains in .venv with CPU torch 2.15.0. For training use .venv-training, torch 2.14.1+cu130 and torchvision 0.29.1+cu130. pip check passed. Synthetic four-example convolution, backpropagation, parameter update and inference passed on CPU and RTX 5080, including torchvision NMS. No gameplay model trained. Reports in data/validation/perception/device-20261216-174247.json and device-20261216-174412.json.

Recreate in a fresh environment from the project root:

```powershell
.venv\Scripts\python -m venv .venv-training
.venv-training\Scripts\python -m pip install -r requirements-training.txt
.venv-training\Scripts\python tools/check_training_device.py
.venv\Scripts\python tools/perception_data.py replay data/calibration/health
$env:PYTHONPATH="tools;src"
.venv\Scripts\python tests/test_perception_data.py
```

Baseline adaptive health detection 8/8 calibration images, no independent labels or accuracy claim. See data/validation/perception/baseline-20261216-174315.json. Three simulated collection checks passed for background rejection, focus/window change rejection and WebP plus JSON sidecar.

Opt in only during private practice. This saves full visible game images, potentially including overlays and chat. Hide sensitive content. Collection is separate from coaching and does not use the microphone. The timer starts immediately. Foreground and window identity are checked before and after capture. Verify live focus switching before accepting this gate.

```powershell
.venv\Scripts\python tools/perception_data.py collect --hero Infernus --scenario full-health --hz 1 --seconds 30
```

Switch into Deadlock, switch away briefly, then return. Replay with the same script using replay followed by the printed data/perception/raw session directory. Check saved frame contents and timestamps. Further work includes varied scenarios, repeatable crops and labels. No live images collected by this development run.

## 16 December 2026 | 4.4B pilot-v1 | Tooling verified, holdouts pending

Foreground pause and resume deferred to next collection by owner. Pilot goal was to test independent health labels, deterministic crops and masked PyTorch batches on the 21 saved Infernus frames. See docs/health-dataset.md for tools, commands and schema. The initial version used tools/build_health.py pilot-v1 data/perception/splits/pilot-v1.json. No new captures.

Codex read current/max digits directly and visually checked the crop grid. Human confirmation pending. Fourteen full, seven partial, range 490/785 to 785/785. No negatives, critical health or independent sessions. Keep the entire session in train. Validation and test arrays deliberately empty. No exact duplicates or adjacent dHash flags. All frozen file hashes matched on a separate rebuild. Hidden Tk editor navigation/save tested on a temporary copy. Six build and loader tests passed. CUDA smoke test produced batches of 8, 8 and 5 RGB tensors at 192 by 128 with optional brightness jitter. No CNN trained.

Evidence under data/perception/versions/pilot-v1 and data/validation/perception/pilot-v1-{loader,comparison}.json. Against provisional labels the classical estimator had 0.31 percentage points MAE overall, 0.93 on seven partial frames, maximum error 3.41 on frame 000014. This is descriptive training-session evidence only. Additional independent, varied sessions and a new versioned split plan are needed before holdout evaluation.

## 4.4B extension | Spoken choices and visible inventory | Experimental

See docs/equipment.md. Added constrained shop selection, opt-in inventory reader, Tab-tagged data collection, separate attempt log, layout calibration and replay. Tested 71 targeted cases across voice, collection and equipment suites. Synthetic scoreboard with local portraits and item icons separated self, ally and opponent. The Knockdown icon collided with Mystical Piano and was rejected. All 21 empty pilot frames had zero confirmed detections (data/validation/perception/equipment-20261216-180319.json). Three local coach text probes selected Healbane vs Abrams, Knockdown vs airborne Vindicta, and the sole affordable option without model inference. No live inventory labels, Tab calibration, accuracy or gameplay speed claim yet. Foreground interruption verification remains pending.

## 16 December 2026 | 4.4A foreground retest and 4.4B inventory calibration

Session 533c61e65bf841b387f80f8cccac0318. Reviewed all 83 game frames and checked matching sidecars and 101 audit entries. 18 unsaved attempts, including 11 between frames 52 and 53 (6.520 seconds). No unrelated window visible in saved images. Foreground pause/resume passed this observational check. Skip causes were not logged. Only 101 attempts in about 91 seconds despite the nominal 2 Hz target.

See docs/equipment.md for reproduction. The player appears to be Seven despite the Infernus metadata. Preserved source files. First visible Healbane at 11, Monster Rounds at 43, Extra Charge at 62. All 67 non-Tab raw detections agreed with this sequence. Three of 16 Tab samples rejected (63, 69, 73). Frame 71 confirmed 3 player items, 25 allied items and 29 enemy items. Pilot calibration counts only, not independent accuracy. The previous 21 empty frames produced zero confirmations. 71 targeted tests passed.

Evidence under data/validation/perception: inv-533c/audit.json and audit.png, equipment-20261216-182917.json and equipment-20261216-182918.json. Profile data/perception/board-v1.json is local and opt-in. Continue collecting independent labelled sessions for the other heroes and HUD states.

## 4.4B.5 | Expanded collection complete, evaluation in progress

All 1,757 frames matched metadata and collection logs. 219 had Tab held. No exact decoded duplicates. The session split in data/perception/splits/expanded-v1.json reserves Infernus, Seven, Abrams and Haze for training (1,140), a second Seven session for development (304) and Shiv for final testing (313, integrity checks only). Excludes both pilots.

The split above applies to equipment. Treat both Seven sessions and Shiv as recordings of other players. Exclude them from health training and scoring via data/perception/health_exclusions.json. Blue and orange bars are outside the live white HUD target. The earlier Seven health results do not measure live performance. Retain provisional readings for reference only. Review Infernus, Abrams and Haze for eligible white HUD examples before assigning separate health splits.

Seven's observed inventory matched 88/88 slots across ten samples. Tab frame 150 matched 39/92 occupied slots across five recognised heroes. Ownership is relative to the observed hero. Expand scoreboard coverage and check additional boards before evaluating equipment on Shiv. See data/validation/perception/expanded-v1/evaluation.json.

## 4.4B.5 | Signed off for dataset expansion and offline baseline evaluation

Supersedes the interim review above. See data/validation/perception/expanded-v1/review.json and docs/equipment.md. Replayed all 843 eligible white HUD frames. Infernus, Abrams and Haze returned 222, 271 and 222 estimates respectively. Sampled every tenth frame starting at 4 and every twentieth starting at 9. All 106 visible readings returned estimates, with 0.565 percentage points mean absolute error and 3.89 maximum. All 20 hidden samples returned unknown. The dark outline retry recovered four missed readings. After prolonged absence, partial readings were withheld at Infernus 198-199, Abrams 265 and Haze 155. These sessions informed development. No independent white HUD match was reserved.

The 29-hero v2 profile matched 56/85 items on Shiv frame 109 before calibration. All 56 had correct ownership. The opt-in 33-hero v3 profile matched 365/365 confirmed slots on four reviewed boards including the shifted Haze layout. The 88 observed HUD item checks still passed. In the four matches v3 returned items for 12 heroes on 199/204 Tab frames, 11 on one and none on four. Two frames lacked the board and two had an obscured player label. The target dummy session is excluded from team evaluation. Labels are provisional and some were corrected after inspecting discrepancies. These are calibration checks. Use a fresh match for independent v3 and white HUD testing before live promotion.

76 targeted voice, perception and equipment regressions and six health build tests passed. Next checkpoint is 4.4C. Full annotation, trained-model evaluation and default live enablement remain separate work.

## 4.4C | In progress | Offline health prototype

Trained health-c3 on CUDA with the session-disjoint health-c1 dataset. See docs/health-dataset.md for the split, reproduction steps and model limitations. Epoch 59 returned all 32 visible Haze readings with 1.86 percentage points mean error but accepted five of 14 absent frames. The classical baseline remains preferable. No live integration. Eleven builder and network tests passed.

Corrected Infernus frames 89 and 94 from 867 to 826 maximum HP after reading enlarged digits. The refreshed 4.4B.5 report now shows 0.538 percentage points aggregate mean error over the original 106 visible samples. The historical sign-off stands.

## 4.4C.4 and 4.4C.5 | Offline improvements complete

See docs/health-dataset.md and data/validation/perception/health-c45-review.json. Reviewed 520 more frames. Two development folds reduced false HUD readings from 23 to zero on 112 absent frames. Guarded C45 returned 497/499 visible readings. Mean error on 492 shared frames fell from 1.887 to 0.428 percentage points. Classical scored 0.582. The C45 maximum guarded error of 6.70 still slightly exceeds classical at 6.50. Trained a separate candidate on all 864 samples and verified replay on Infernus. Fourteen targeted tests passed. No live model switch. Next is fresh 4.4C.6 evaluation before performance and integration review.

## 4.4C.6 | Bebop independent visible-health evaluation complete

Fresh session eccf52f164cf4d7388ba11f7a67e34fb. Frozen model and classical replay before scoring. All 315 frames at 1080p have provisional visible digit labels. No matching training file hashes. 317 attempts, two skips, 298.26 seconds, no gap over two seconds. No independent test of sustained focus loss, hidden HUD or respawn in this collection.

C45 returned 314 readings versus 296 classical. On 295 shared frames mean absolute errors were 0.956 and 1.077 percentage points. On 76 frames at or below 20 percent HP, C45 returned all 76 and classical returned 57. Classical was more accurate on those 57 shared low frames (1.31 versus 1.93 points). C45 flagged five readings above the threshold as low. Frame 107 was withheld. Worst C45 error was 6.63 points during rapid healing. No tuning on Bebop.

Proceed to 4.4C.7 performance and shadow integration only. Keep existing coaching defaults. Include death, respawn, menus, focus loss and rapid healing in shadow validation before promotion. Evidence in data/validation/perception/c6/audit.json and health.json. Run tools/review_health_c6.py to reproduce the comparison and build snapshots.

## 4.4C.7 | Offline benchmark complete, live shadow evaluation pending

See docs/health-shadow.md and data/validation/perception/c7. CPU and CUDA agreed across 315 Bebop frames. New healing and threshold handling only affects shadow logs. Keep existing coaching defaults until a fresh session verifies visibility, critical readings, rapid healing, respawn, foreground pauses and gameplay overhead. Prior Seven and Shiv equipment references remain separate and unchanged.

## 4.4C.7 | Live comparison reviewed | Ready for 4.4D development

Session data/validation/perception/c7/live-20261221-212324-05b376. See displayed-hp.json and review.json. Provisional readings from all 575 saved crops, including the displayed total during cyan overlays. No retraining. Both readers correctly withheld all 22 hidden frames. Adjusted C45 returned 550/553 visible readings and classical 545/553. On 543 shared frames mean absolute errors were 0.564 and 1.170 percentage points. On 480 shared non-full frames the gap narrowed to 0.638 versus 0.698. Seven healing adjustments reduced mean error on those frames from 2.53 to 0.52 points.

Allow 4.4D work to proceed. Keep live coaching defaults unchanged. Shadow status missed low HP on frame 229 and flagged false low on 486 and 487. Another 53 frames were borderline. Address before automatic alerts. Nine foreground skips before first capture and 25 between frames 161 and 162. The maximum recorded cycle was 102.8 ms against a 500 ms target interval. Actual game FPS and stutter were not measured.

## 4.4C | Signed off 22 December 2026

Accepted for tactical context. Classical remains the live reader. C45 stays in shadow. Use fresh health alongside recent damage, support and pressure for push or retreat advice. No automatic low-health calls.

Replayed the 575 frames in c7/live-20261221-212324-05b376 against provisional displayed HP. See threshold-review.json in that folder. Treat 17–23% inclusive and estimates straddling that range as uncertain. Frames 229, 486 and 487 now abstain. C45 borderline readings rose from 53 to 66. It returned 32 low and 452 normal, with three visible unknowns. Classical returned 24 low, 452 normal, 69 borderline and eight visible unknowns. Both withheld all 22 hidden frames. Neither made an opposite definite call against the 20% reference on this calibration session. Independent accuracy near the threshold remains unverified.

## 4.4D | In progress | Purchase decisions and visible threats

Prioritize what to buy now or save for, accounting for spendable souls, existing purchases, enemy builds and team composition. Use hero abilities and play style to refine choices. Map positioning needs independent validation before it informs advice. Health is secondary tactical context.

- Six Abrams frames supplied digit templates. Run tools/calibrate_souls.py and tools/evaluate_souls.py from the project root. See data/validation/perception/souls-v1.json. On sampled Shiv and Bebop frames the template reader accepted 117/126 visible balances, all exact, at 0.62 ms median. It rejected 14/14 controls. Basic Tesseract got 51/84 accepted values right at 82.82 ms median and accepted nine controls. These are single-frame results. Live requires two equal readings within 1.2 seconds and a latest frame under one second old. English 1920x1080 only.
- Recorded Bebop balances changed a spoken Monster Rounds versus Knockdown choice from Monster Rounds at 841 to saving 703 at 97. Seven and Shiv scoreboard snapshots exercise targeted threat extraction. The tests use a mock language model. Actual spoken reasoning still needs review.
- The experimental map reader logs repeated marker regions only. Coverage was intermittent on recorded frames at simulated 0.4 second spacing. No location claims, identities, counts or inferred rotations go to coaching.

For the next live check substitute the actual hero for Infernus.

```powershell
.\.venv\Scripts\python.exe tests\run_fast_voice_b.py --microphone 1 --player-hero Infernus --inventory-profile data/perception/board-v3.json --souls --map-shadow --no-vision
```

Compare the same spoken choices before and after spending. Check a named opponent after holding Tab, repeat after a build change and verify ownership. Test focus loss and balance recovery. Compare logged marker regions against independently observed map positions. Review data/validation/fast_coaching_43b reports for fresh budget coverage, spoken recommendations and frame timing. Automatic match clock recognition and reliable enemy tracking remain open.

## 4.4D | Match timing and purchase progression | Offline checks complete, live verification pending

The existing --souls option now enables both readers on the English 1920x1080 HUD. The clock uses two consecutive compatible readings, clears on capture loss and supplies no time from a frame aged one second or older. Explicit phase requests take precedence. Estimated phases change at 10 and 20 minutes. These are provisional coaching cutoffs.

Run tools/calibrate_clock.py to rebuild from Infernus, Abrams and Haze. Run tools/evaluate_clock.py to score every twentieth frame through frame 280 of the other three recordings. See data/validation/perception/clock-v1.json and clock-v1-samples.png. The clock accepted 40/45 single-frame samples with all accepted values exact. The two-frame rule can further reduce coverage. No live accuracy claim.

Purchase plans use the local item catalogue, component chains, reported or visible inventory, phase popularity and enemy item mechanics. Existing upgrades block their components from being suggested again. A component credit is an estimate from local catalogue prices. Confirm the actual shop price before relying on it. The planner treats a direct uncovered threat as a reason to save even when another choice is affordable. Otherwise it prefers a phase upgrade within 200, 400 or 800 souls in early, mid or late game, respectively, before looking for affordable alternatives. These margins are tunable heuristics. Neither a recommendation nor a balance decrease confirms a purchase. A follow-up asking whether you can afford it now rechecks the previous planned item for up to 90 seconds.

81 targeted tests passed. Two Bebop frames with simulated half-second spacing supplied 2m08s and 841 souls together. The planner selected Mystic Burst for 800 with no supplied inventory. The recorded late-game boards with simulated budgets switched from saving 400 at 2800 to buying at 3200 for the weapon damage threat. The Shiv board already contained Healbane and Decay. These offline scenarios exercise planning independently of speech recognition. Slot availability, physical shop access, live discounts and optimal timing remain unverified.

Use the previous command with the actual hero. Ask whether to buy or save at different balances, compare a spoken pair, hold Tab and ask about an opponent, recheck affordability, then buy and ask what comes next. Inspect plan, live_context.match_seconds, live_context.available_souls and route.known.counter_evidence in each applicable turn. Compare the spoken answer with the actual shop, inventory and clock. The report location remains data/validation/fast_coaching_43b. Map monitoring remains observational only.

## 4.4D.1–4.4D.7 | Doorman corrective pass

Source session 20261225-225334 under data/validation/fast_coaching_43b. Preserve report.json. Run .venv\Scripts\python tools/replay_doorman.py with the installed Ollama qwen3-vl:8b-instruct on localhost, then .venv\Scripts\python tools/audit_doorman.py. The replay uses saved transcripts and live context. Turns 3, 4, 40 and 42 lacked a saved context and use the preceding observation without inventing equipment. Only originally played replies update dialogue history. The clock follows recorded timestamps. Cancelled questions are evaluated, without simulating cancellation, deadlines, microphone or playback.

1. Match phase may persist up to 30 seconds within a continuous capture, excluding ambiguous phase boundaries. Never extrapolate the displayed time or a spending balance. A brief missed digit read may bridge matching positive samples. Unreadable frames publish no budget. The recorded observations support 5,090 additional phase estimates, including 2,517 with a balance. Raw live digit crops are unavailable for independent accuracy measurement.
2. Inventory and team questions read recent structured equipment directly. Give partial examples or ask for Tab. No lane or location claims from the board.
3. Price both planned and fallback choices with component credit. Block known owned items and consumed components. Without a balance, quote applicable upgrade prices and ask for spendable souls. Costs remain local catalogue estimates.
4. Route Infernus fire damage to spirit resistance. Separate damage triggers from damage caused. Defer optional anti-air when the user explicitly reports little pressure. Reserve ability evidence for relevant questions. Hotel Guest descriptions come from the local catalogue.
5. Added item vocabulary to Whisper and narrow transcript repairs. Replay checks text normalization only.
6. Revisit a pending purchase after a balance or phase clarification. Distinguish reported prices from budgets. Suppress speech on an explicit request for silence.
7. Review replay-44d.json alongside audit-44d.json. Check recommendations against known ownership, pricing, spoken options and budgets. Mechanical acceptance does not score tactical judgement. No sign-off on live recognition or in-game responsiveness from transcript replay.

## 4.4D | Signed off after the second Doorman live test

Accepted for numerical resources and budget calculations. The labelled set returned 117/117 exact accepted soul readings (9 abstentions, 14/14 negative controls rejected) and 40/40 exact accepted clocks (5 abstentions). All 15 plans from 20261225-233552 used fresh balances with correct local price and shortfall arithmetic. See data/validation/fast_coaching_43b/20261225-233552/doorman-44d-review.md. No independent live digit labels. Exact objective timers remain unverified. Carry inventory identity, missed items, follow-ups and counter-buy relevance into 4.4E.

## 4.4E.1–4.4E.4 | Implemented and checked offline | Live validation pending

1. The 1080p English reader checks spectator, respawn and shop markers. Unverified and spectated HUD slots cannot establish ownership. Tab uses its own matched player portrait and stays independent of camera ownership. The first frame after changing views is sampled immediately, with two matching samples required. Capture loss clears visual state. Reports include inventory_view and per-turn inventory details.
2. Missing items prevent duplicate suggestions for up to 180 seconds. Earlier items cannot authorize a purchase discount. Conditional quotes can mention them and request confirmation. Confirmed upgrades remove consumed components. A reported sale overrides older visual evidence. A recommendation alone never establishes ownership.
3. Team evidence stays separate by role, hero and slot for up to 30 seconds. Slot changes and upgrades replace older entries. Ask about a named hero or the teams after pressing Tab.
4. Added direct named-item quotes, conditional next purchases, individual and team counter questions, ability-specific follow-ups and clarifications for unknown damage. An unavailable balance cannot trigger an unconditional buy. No claim of ability readiness.

The two original Doorman sessions remain intact. Each contains a separate replay-44e4.json and audit-44e4.json. All 197 transcript turns completed. The checks covered 33 structured plans, 20 recommendations and 22 specific answers, including the Tankbuster omission and both Calico inventory swaps. Twelve turns lacked saved context. Replay used preceding observations for them without inventing equipment. The original logs have no camera crops. Replay therefore rejects unverified HUD items when player health is unavailable. It cannot measure the new visual markers directly.

The local marker regression set passed 19/19 on selected saved frames including six spectator views. This set includes correlated recordings and supplies the Tab and health inputs separately. A simulated 10 Hz live loop over Seven's saved frames read 45 Tab items across all three roles. 103 targeted unit and integration tests passed. See data/validation/perception/e1/marker-check.json.

Run tools/evaluate_views.py for marker regression, tools/replay_doorman.py --inventory with local Ollama for both transcript replays, and tools/audit_inventory_replays.py for the saved checks. Next, validate the live shop, death/spectate, Tab, respawn and upgrade transitions. Verify named-item pricing with the HUD obscured, teammate isolation, spoken corrections and follow-up questions. Ability icon and cooldown classification remain separate work.
