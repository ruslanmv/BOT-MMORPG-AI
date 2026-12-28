# Four explorer checks for the PC and Claude Code

**Start with item panels.** Review encounters next while the PC inventories independent full frames. The wall prototype can run in parallel. None of these commands starts the explorer, changes a game setting, installs a helper or sends a game input.

Run from the repository root in the existing Python environment with NumPy and OpenCV. Use private data on the PC only. The reported 394 panels and 139 encounters are candidate pools. Count distinct usable examples after exclusions. One person should review each batch at a time.

## 1. Sort panels in place

```bash
python devtools/meeting_review/quick_review.py panels --status
python devtools/meeting_review/quick_review.py panels
```

The page opens on this computer only. Press **1** for an item or flower, **2** for another prompt such as talk or shop, **3** for a chest and **4** to skip an unclear, repeated or previously used example. Click the image to zoom. Undo corrects a misclick. Ctrl+C closes the local server. Restart the same command to resume. Keep the helper and game closed during review.

The reviewer interleaves runs under `.dev-data/game_sessions/<run>/prompts`. It reads numbered PNGs, ignores finder-selected `find_*.png` and eliminates byte-identical copies. It cannot identify every near-duplicate or a panel used to make a template. Exclude these and use separate locations. Keep difficult cases. Unanswered and skipped cards never become negatives. Local review logs contain private relative paths and image hashes.

Freeze the examples before scoring. The checker needs at least 20 held-out items and 30 explicit other prompts. It requires ≥95% recognition and zero false actions on the others. The requested no-mistakes check also requires every item correct and no chest mistaken for an item. The [item guide](../outdoor_map/AUTOLOOT.md) asks for at least 100 items at ≥95%. Collect enough for that stronger check before claiming the guide passed. Chest results are independent. Identifying a prompt in reach does not teach a route to a flower.

```bash
python devtools/meeting_review/quick_review.py panels --score
```

The command uses the existing prompt icons in `.dev-data/game_sessions/prompt_kinds` or the private path given by `--kinds`. Read all three results, including `item_no_errors` and `item_guide_100`. The process exit code for panels reflects the no-mistakes check. No local approval file is replaced.

## 2. Check enemy bars independently

```bash
python devtools/meeting_review/quick_review.py bars --status
python devtools/meeting_review/quick_review.py bars
python devtools/meeting_review/quick_review.py bars --score
```

Use **1** for a visible enemy bar, **2** for no bar and **3** for unsure or already used. These must be full frames under `<run>/pictures`. The attack-level check is separate. A person still has to verify ≥50 positives and ≥50 negatives. The [bar checker](../enemy_eyes/healthbar.py) requires ≥80% recall and ≤2% false positives. The 19 historical positives leave at least 31 more only if all 19 are eligible. Earlier examples informed detector changes. Start with fresh held-out runs if provenance is uncertain.

If there are no numbered frames, the night loop may have recorded video only. Meeting thumbnails were selected by an alert and resized. They would bias the bar check. Once a private output drive has sufficient space, the optional sampler takes full frames at predetermined intervals across completed local clips. Use one file or a flat folder of held-out clips. Replace the first path below. The destination must be new.

```bash
python devtools/meeting_review/sample_frames.py --videos "PATH_TO_HELD_OUT_CLIPS" --out .dev-data/review-frames
python devtools/meeting_review/quick_review.py bars --sessions .dev-data/review-frames
python devtools/meeting_review/quick_review.py bars --sessions .dev-data/review-frames --score
```

The default limits are 150 frames, 500 MB and a 20 GB free-space reserve. The sampler never deletes files. It reports unreadable samples or a stopped batch. Inspect the private manifest for clip coverage and timing gaps. Sample counts do not guarantee enough positives. Avoid adjacent frames from the same encounter.

**Low disk space** — Keep recording paused. Both reviews and `--score` work in place with a small answer log. Do not copy, compress, move, upload or delete the overnight videos without approval. First inventory files, sizes, missing runs and exact duplicates privately. Preserve incidents, successful controls and time-aligned logs. If a separate private archive is approved, verify a copy by size, checksum and playback before considering any cleanup. Seek separate approval for an exact deletion list.

Optional `--export .dev-data/sorted-panels` or `--export .dev-data/sorted-bars` on the matching review command makes a new sorted copy for the original folder-based tools, only with space remaining. Use the same `--sessions` as the review. In-place scoring needs no export. Neither action writes `checked.json` or `bars_checked.json`. Keep existing checks and feature switches separate.

## 3. Judge distinct encounters

```bash
python devtools/meeting_review/review.py --status
python devtools/meeting_review/review.py
```

Use **1** for one weak enemy, **2** for strong or multiple, **3** for none, **4** for unclear. Inspect the thumbnails before deciding. The [existing reviewer](README.md) records real human decisions directly in its local review files. It reveals the proposed action after the answer. Count only observation-only encounters from the version under review. Keep failures, exclude unresolved evidence and do not mix software versions to reach a target.

Require ≥50 distinct counted encounters, ≥10 proposed fights, zero proposals against a strong enemy or group and at most two against nothing. Recheck `--status` and preserve the separate level and bar results. Readiness does not enable fighting.

## 4. Find a gap before asking for more data

```bash
python -m pytest -q tests/test_outdoor_corridor.py
```

Use the [offline wall replay design](../outdoor_obstacles/CORRIDOR.md) with the existing three camera-relative scores. Require repeated evidence for the center and both sides of a gap. Prefer the same side through small heading changes, exclude recently failed approaches and abstain if a hazard check is missing. No steering default changed. Existing step logs alone lack these visual scores.

If aligned development footage is missing, prepare the existing demonstration recorder after resolving storage. Three or four short, consented walks showing left and right detours, dead ends and returning to the route are more useful than another long unattended recording. Defer any depth model and cloud image processing. Neither is required to run the synthetic test. Relative depth needs calibration and cannot certify a safe drop.

**Use the large map and minimap together.** Compare candidate routes on a zoomed map, confirm position on the minimap and check the next opening in the forward view. The [two-map replay](../outdoor_map/checks/DUAL_MAP.md) explains the Springvale example and how to verify the alignment. Map art alone cannot identify a cliff.

## What to report

Return only counts and versions. Include exclusions, category totals, errors, false actions, unresolved encounters, proposed fights, hazard vetoes and side switches. State explicitly which checks remain incomplete. Keep private media, hashes, local paths and map coordinates on the PC.
