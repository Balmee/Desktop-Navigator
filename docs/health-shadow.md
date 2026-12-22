# 4.4C.7 | Parallel health test

Run from the AURA root with Deadlock in a 1920x1080 match. The voice and training environments remain separate. The shadow harness starts the local model worker, waits up to 90 seconds for foreground Deadlock and begins its five-minute wall timer on the first accepted frame. It does not start speech, send inputs, change coaching or require H. Ctrl+C ends early. The timer continues during Alt-Tab.

~~~powershell
.venv\Scripts\python tools/health_shadow.py live --device cpu --seconds 300 --hz 2
~~~

Keep overlays containing private information off the game. The existing observer captures the desktop in memory and crops the game window. The harness checks foreground process and window before and after capture and again before accepting results. It logs skip reasons, discards ineligible frames, resets temporal state after focus loss and rejects a size mismatch. Only the 200x300 health region is saved as PNG. No full screenshots, window titles or audio are saved. Evidence goes under data/validation/perception/c7/live-* in events.jsonl, summary.json and numbered crops. Review against displayed digits. Do not interpret a missing prediction as zero. For a cropped digit or uncertain label, exclude it from numeric scoring and count it separately.

Use a bot match. Include full health, heavy damage, a gradual crossing near 20 percent, a fast heal, death, respawn, shop and Tab. Switch away once for 5-10 seconds and return. Note stutter or FPS change, especially during combat. A shop or Tab screen can still show HP. Score visibility from the actual crop. Keep recorded builds separate from live ownership.

## Offline benchmark

Reproduce with tools/health_shadow.py benchmark --device cpu and --device cuda from the voice environment. Each overwrites its own benchmark directory. Five paired warmup frames then 315 chronological Bebop frames. Wall time excludes image decoding, game capture and writing crops. Worker time includes preprocessing. Round trip includes scheduling, crop and transfer through local pipes. Pair time ends after both readers and the experimental adjustment. The two reader times overlap. The classical algorithm always runs on CPU. The replay used a Ryzen 9 9950X and RTX 5080. Worker peak working sets were 610 MiB CPU and 1352 MiB CUDA. PyTorch peak allocations were 33.1 MiB on CUDA, excluding driver/context overhead. No game FPS claim.

| Neural device | Prediction median | Round trip median / p95 | Pair median / p95 |
| --- | --- | --- | --- |
| CPU | 1.58 ms | 3.04 / 3.67 ms | 40.54 / 43.66 ms |
| CUDA | 2.37 ms | 4.01 / 6.27 ms | 37.86 / 41.67 ms |

Both produced identical raw fractions. Prefer CPU for low single-frame neural latency and lower memory use. The CUDA run had a slightly faster pair time driven by variation in the classical reader. Measure real capture overhead in game.

## Experimental health reporting

Preserve the classical result, the model output and the guarded unadjusted reading. Adjust only when green healing evidence coincides with a rising fraction across consecutive valid readings. Cap the correction at 4.5 percentage points. Report borderline if the interval between raw and adjusted values overlaps 18-22 percent. This is a provisional uncertainty band, not a coaching trigger.

Bebop development replay yielded 314 valid readings with mean absolute error down from 0.966 to 0.785 percentage points. Six errors above five points fell to zero. The 21 borderline and one unknown decisions remain explicit. The prior classical reader returned 296 readings. The adjusted historical fold replays reduced Abrams mean error from 0.614 to 0.522 and Haze from 0.239 to 0.176. The Abrams maximum remained 6.70. No fresh evaluation of the adjustment yet.
