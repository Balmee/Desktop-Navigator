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

