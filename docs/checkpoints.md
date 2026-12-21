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
