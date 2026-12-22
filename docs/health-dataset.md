# AURA 4.4B | Health annotation and preprocessing

Run the commands from the project root. No command here captures the desktop or starts the coach. Raw and derived data remain local under the ignored data directory.

## Review the pilot

Open the editable labels with the voice environment (Pillow and Tk). Use an alias for the reviewer.

```powershell
.venv\Scripts\python tools/annotate_health.py e52c9eee4886457ba26b0c9d124b5df6 --reviewer owner
```

The editor shows the game frame and the calibrated region. Enter saves and advances. Page Up and Page Down browse. Remove the pending-review note when confirming a frame. The working annotations are stored in data/perception/annotations/<session>.json. Each save updates that frame's reviewer. The frozen version is unaffected.

For a new session add --box 400 640 600 940 only if the HUD matches this 1920 by 1080 calibration. Coordinates are left/top inclusive and right/bottom exclusive in source pixels. Check alignment on each new session. The editor stores normalized coordinates. Use a new session if resolution, HUD layout or scale changes. The tool does not infer scale.

## Label policy

Read current and maximum from the player's own HUD in that frame. Ignore the session scenario, nearby health bars, damage popups, previous frames and detector estimates. Enter integer current and maximum together. Zero is valid only if explicitly displayed. Visible bars with unreadable digits have both numbers blank. The builder computes current divided by maximum. Do not round the label.

| State | When to use | Visibility target | Fraction target |
|---|---|---|---|
| visible | Player bar identifiable | 1 | Only with readable digits |
| absent | No player bar in a valid game frame, including a menu without it | 0 | Masked |
| obscured | Overlay, tooltip or crop hides the bar | Masked | Masked |
| unknown | Ambiguous HUD or transition | Masked | Masked |

Use notes for uncertainty, death, shop, other bars, lighting and transient effects. Death does not imply zero. Exclude invalid or non-game captures from the dataset. Report any foreground failures before collection continues. Unknown labels use zero placeholders only in tensors. Apply fraction_valid and visibility_valid separately and skip a loss if its mask is empty.

Only health is implemented. Future extensions should keep current spendable souls distinct from net worth, use per-slot ability states ready/locked/cooldown/unknown with seconds only when legible, record inventory slots as empty/known item/unknown, and separate the visible portrait from configured hero. Record visible entity boxes in normalized xyxy coordinates with class and occlusion, and scene states only when observable. Unlabelled fields are unknown.

## Freeze and verify

A plan JSON lists independent session IDs in train, val and test arrays. Keep recordings from the same continuous play session in one split, even if the collector restarted. Assign later sessions before inspecting model performance. Never split adjacent frames randomly. For this pilot the only session is train and the two holdouts are empty. The loader rejects empty splits.

```powershell
.venv\Scripts\python tools/build_health.py pilot-v2 data/perception/splits/pilot-v1.json
.venv-training\Scripts\python tools/check_health_loader.py data/perception/versions/pilot-v2
.venv-training\Scripts\python tests/test_health_build.py
```

Use a new version name on each build. For new sessions create a new split plan. Reproduce the pilot with the frozen plan and annotations in versions/pilot-v1 plus the original raw frames. Original build used Pillow 13.0.0. Check the actual builder version when comparing hashes.

The builder verifies parent hashes, resolution and metadata. Identical decoded frames or resized crops are deduplicated within a split. Conflicts and exact cross-split duplicates fail the build. Adjacent frames in one session within three horizontal difference-hash bits are flagged for review. This heuristic does not guarantee different sessions are independent. Inspect summary.json and review-*.png before training. hashes.json covers the frozen annotation copies, split plan, manifests, PNG crops, grids and summary.

The model receives RGB crops only, resized by Lanczos to 128 wide by 192 high and normalized to [-1,1]. Optional train-only brightness jitter is limited to five percent. No flip, spatial jitter or labels are rendered into model inputs. The HUD includes digits, so a future bar-only experiment should mask digits and compare against the intact crop. A fixed maximum of 785 and one hero make shortcuts likely. This pilot is unsuitable for generalization claims.

## Next collection

Verify an Alt-Tab gap with saved frames on both sides next time. Collect separate sessions with damage and recovery below 20%, partial health, death, menus, obscured HUD and different heroes and lighting. Keep unrelated applications out of the dataset. Reserve independent sessions for validation and final testing. Do not use the final test set for tuning.


## 4.4C | First offline health model

The frozen health-c1 dataset contains 344 provisional digit and visibility labels. The training split contains 232 Infernus frames and 21 pilot frames, including only five absent frames in total. Validation uses 45 sampled Abrams frames. Test uses 46 sampled Haze frames. Neither Seven nor Shiv contributes health data. No exact duplicates were found. Ten adjacent pairs were flagged as similar. The test session was unseen by model fitting and selection, but prior classical calibration used these matches.

The 3,906-parameter health-c3 hybrid samples a strip inside the tilted bar. A colour check selects native or expanded geometry. The network predicts per-row fill and HUD presence. A bottom-anchored boundary gives the fraction. Visibility below 0.5 means abstain. A crop that lacks outline support also fails the visibility check. Training uses masked losses, brightness jitter and oversampled absent frames. Select among 60 epochs by validation visibility errors then mean absolute error across all visible validation examples. The first two exploratory architectures are superseded.

| Split | Visible returned | False detections | Model mean error in percentage points | Classical mean error |
| --- | --- | --- | --- | --- |
| Abrams validation | 40/40 | 0/5 | 1.60 | 0.62 |
| Haze test | 32/32 | 5/14 | 1.86 | 0.25 |

The classical reader abstained on all 19 hidden samples. It ran on sequential full frames. The hybrid ran on isolated crops. Keep the classical reader in use. Haze is now a historical evaluation set. Collect a new independent match before claiming generalisation for a future version. Prioritise varied hidden HUD, shop, death, spectator transitions and respawn examples for training. Keep spectator-colour HP out of regression.

Run from the project root. The first command scores the saved checkpoint. The next two commands create a separate dataset and model for a new experiment. Use fresh output names.
 
~~~powershell
.venv-training\Scripts\python tools/train_health.py data/perception/versions/health-c1 data/perception/models/health-c3 --test
.venv\Scripts\python tools/build_health.py health-repeat data/perception/splits/health-c1.json --reviewed-only
.venv-training\Scripts\python tools/train_health.py data/perception/versions/health-repeat data/perception/models/health-repeat
~~~

The reviewed-only flag selects annotated frames in partial sessions. Strict full-session builds remain the default. Models and reports are local under data/perception/models. Use best.pt with settings.json and the matching frozen dataset. The test command checks both hashes before scoring.

## 4.4C.4 and 4.4C.5 | Offline development complete

Reviewed 520 additional Abrams and Haze frames by visible digits and HUD state. The health-c45 build has 864 provisional labels including 117 absent and 747 visible frames. Spectator sessions remain excluded. No exact duplicates. Source annotations are editable. The frozen health-c1 dataset remains unchanged.

The model checks contrast across the slanted outline, samples 256 positions including the exposed tip, and uses the weakest RGB channel to separate pale HP from damage and healing overlays. The critical-hit path estimates the enlarged bar boundary only when red outline segments and pale fill are visible at the lower crop edge. HealthSequence withholds partial readings on reacquisition and at most one additional rapidly rising frame. Use the sequence wrapper in chronological order. Raw predictions alone can be off by 37.89 percentage points on respawn.

Two 60-epoch fits left out the entire evaluated session during weight training. Fold 2 trained on the pilot, Infernus and Haze and scored Abrams. Fold 3 swapped Abrams and Haze. Both sessions informed feature design, so these are development results. The prior Haze test is retired. Use tools/review_health_c45.py for the current comparison including the critical-hit correction added after fitting. The archived training histories and val.json files describe the earlier inference path without that correction or the sequence guard.

| Method | Visible returned out of 499 | False readings on 112 absent | Mean error on 492 common frames in percentage points |
| --- | --- | --- | --- |
| C3 | 498 | 23 | 1.887 |
| C45 with sequence guard | 497 | 0 | 0.428 |
| Classical | 493 | 0 | 0.582 |

C45 withheld Abrams 265 and Haze 155. Across its 497 readings mean error was 0.446 points and maximum 6.70. The classical maximum was 6.50 on 493 readings. The final candidate trained on all four eligible sessions. Its training check is separate from the fold results. No independent score yet. Use a new session for 4.4C.6, collected during actual play with the normal 1080p HUD.

~~~powershell
.venv-training\Scripts\python tools/review_health_c45.py
.venv\Scripts\python tools/perception_data.py collect --hero Abrams --scenario health-c6-fresh --seconds 300 --hz 2 --equipment
~~~

For another hero, change Abrams to the actual hero. Score the new folder with tools/replay_health_c45.py in the training environment and tools/perception_data.py replay in the voice environment. Both commands take the session folder. Freeze predictions before further changes. Review digits separately. The live coach remains unchanged.

To reproduce training, use tools/build_health.py with the matching plans health-c45-2, health-c45-3 and health-c45 from data/perception/splits, choosing fresh version names. Use tools/train_health.py VERSION_DIRECTORY NEW_RUN_DIRECTORY --architecture health-c45. The comparison script reads the original edge-2 and edge-3 runs. The replay script reads the final health-c45 checkpoint.
