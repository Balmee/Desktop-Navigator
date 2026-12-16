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
