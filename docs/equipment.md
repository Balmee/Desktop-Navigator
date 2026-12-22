# Visible equipment and spoken choices | 4.4B inventory extension

## Coaching

Use the normal H runner. Name two to four catalogue items in a single question, for example "Should I buy Healbane or Knockdown against Abrams?" or "Choose between Toxic Bullets and Healbane." Use exact names. Partial matches can require clarification. Explicitly report purchases or sales. Decisions never buy anything or imply that an item was purchased. Known ownership and current spending limits filter the menu. When one eligible choice remains AURA can respond without another model call.

Personal recognition is experimental. Add --inventory to tests/run_fast_voice_b.py with --player-hero Infernus for the pilot 1920x1080 layout. The normal HUD has 12 slots. Currently visible items are partial evidence, not complete inventory or purchase history. Do not use a different hero than the one configured. Use a new session for a new match.

## First real equipment session

In private practice, hide sensitive chat, overlays and notifications. Captures contain visible players' names. Keep all images local. Use the voice environment in a second PowerShell window if coaching is running. The collector stores full game frames independently of coaching.

```powershell
.venv\Scripts\python tools/perception_data.py collect --equipment --hero Infernus --scenario inventory --hz 2 --seconds 90
```

Return to Deadlock promptly. Show empty slots, then buy two or three known items separately. Close the shop after each change. Leave the normal HUD visible for several seconds. Hold Tab for 3 seconds before and after purchases. Include populated allied and opposing rows when possible. Include a sale or upgrade. Switch away for 5 seconds midway and return. Note the items and heroes independently to check the reader. The collector rejects changes of focus or Tab state across capture and logs saved/skipped attempts separately under data/perception/collection_logs. Skips do not prove their cause. Tab is a capture hint, not proof of a visible scoreboard.

## Calibration and offline validation

Use a stable Tab frame. Draw a box tightly around a portrait on side A, then draw each item slot for that portrait including empty ones. Select side A or B again for each next portrait. Use consistent sides. Draw icon artwork, excluding text and borders. The profile stores geometry only. Confirm the HUD coordinates separately for changed layouts. Replace SESSION and FRAME with real identifiers.

```powershell
.venv\Scripts\python tools/equipment.py calibrate data/perception/raw/SESSION/FRAME.webp --profile data/perception/board-v1.json
.venv\Scripts\python tools/equipment.py replay data/perception/raw/SESSION --profile data/perception/board-v1.json
.venv\Scripts\python tests/run_fast_voice_b.py --player-hero Infernus --inventory-profile data/perception/board-v1.json
```

The reader compares greyscale icon crops against the local asset library. Provisional correlation threshold 0.86 and margin 0.06, two successive observations required. A unique configured player portrait establishes the friendly side. Unmatched slots stay unknown. A changed layout or team assignment can introduce errors. No input injection. Scoreboard observations expire after 30 seconds, personal HUD after 4 seconds, and focus loss clears the visual cache. Shared artwork can be unresolvable, including Knockdown and Mystical Piano. Advice uses recent equipment grouped by hero and side, with selected item effects from the catalogue. Only self items affect personal ownership exclusion.

Before enabling by default, manually check actual slot crops, unknowns, role confusion, false positives, slot changes, time to recognition and coaching latency. Evaluate on separate matches. Use the collection as input for further inventory annotation and learned recognition in 4.4E. No trained item classifier yet.

## Calibrated pilot profile | 16 December 2026

Use the calibrated profile explicitly. The older --inventory flag alone uses simplified artwork and no scoreboard. Use the actual player hero for the current match. Choosing another hero can invert team attribution. The original session was tagged Infernus but Seven matches the player's inventory, abilities and scoreboard. The replay override applies only to this session ID. Raw metadata remains unchanged.

```powershell
.venv\Scripts\python tools/equipment.py replay data/perception/raw/533c61e65bf841b387f80f8cccac0318 --profile data/perception/board-v1.json
.venv\Scripts\python tests/run_fast_voice_b.py --microphone 1 --player-hero Seven --inventory-profile data/perception/board-v1.json --no-vision
```

The calibrated reader compares 12 HUD slots with a second grid 40 pixels higher in the shop. Tab uses 12 columns of up to 12 items. Full shop art is cached locally in data/knowledge/shop_tiles, with SHA-256 checks. To reconstruct missing public shop art explicitly run tools/cache_shop_tiles.py from the voice environment with network access. This setup step reads the local shop catalogue and never reads captured frames.

The 1920x1080 English profile uses printed hero-label templates from frame 36, excluding player handles. It covers Mo & Krill, Viscous, Wraith, Abrams, Seven, Ivy, Calico, Haze, Nurse Harrow, Apollo, Vyper and Paige. Unmatched labels are omitted. No team update without a unique matching player label. Tab may need to be held for a second or two. Item correlation requires 0.89 with a 0.06 margin or 0.91 for the ribbon-masked pass. Two observations confirm a slot. Results are provisional, especially for new heroes, changed HUD scale, overlays, active cooldowns and later inventory tiers. This is template matching, not a trained model. Next evaluate on a separate match and independently verify item identities. The manual rectangle editor creates legacy profiles only.

## 4.4B.5 | Expanded 1080p profile

Use data/perception/board-v3.json with --inventory-profile and the actual --player-hero. This opt-in profile contains 33 English printed hero labels. A second layout moves the entire grid down eight pixels. The alternate layout requires at least three recognised heroes and is tried only when no standard labels match. A hidden player label prevents a fresh team update. Previously confirmed observations still use their normal expiry.

Rebuild board-v2.json with .venv\Scripts\python tools/expand_board.py. This version includes labels from the Seven development match. It recognised eight heroes on the independent Shiv match. Adding --post-test builds board-v3.json with the four additional labels from Shiv. The latter replay measures calibration only. Another match is needed for an independent v3 estimate.

Use .venv\Scripts\python tools/review_44b5.py to rescore the archived reports in data/validation/perception. The original tools/evaluate_expansion.py scores the earlier v1 baseline. The provisional visual references include corrections after review of disputed artwork. See expanded-v1/disputed.png, geist.png and hazezoom.png. Hero counts in review.json count heroes with at least one matched item. All ownership checks are relative to the configured player or observed hero.

## Late-game build references

data/perception/equipment/late-game-builds.json contains 11 Seven and eight Shiv scoreboard snapshots from two recorded matches. One snapshot per usable Tab hold, chosen by most fresh confirmed slots across all twelve heroes. The clock samples for frames 10 and 275 are 23:56 to 28:13 for Seven and 17:11 to 20:37 for Shiv. Roles are relative to the observed hero. Preserve these for build and counter-buy evaluation. Do not treat inferred inventories as the current user's purchases, missing icons as sales, or repeated snapshots as independent matches. The target-dummy Seven recording belongs to purchase calibration. Health exclusions remain separate.
