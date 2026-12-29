# Wall eyes on Genshin: results of 2026-12-29 (numbers only)

PC training session. Offline, GPU (cuda). Nothing steers the game; no approval file; weights and pictures stay on the PC.

## Data
- Feature dataset from the explorer's own runs (`devtools/learning_lab/video_features.py`): 2 frames per second laid over the run notes.
  41 runs (42 left out: 32 video did not fit its notes, 10 too few notes), 12,751 frames.
- Label "not open ahead" = `stuck_2s` (a wall/climb incident within 2.5 s); "open" = walking screen and moved > 1 map px in 2 s.
  Used: 11,526 pictures, 702 stuck.
- Split: whole map AREAS never learned from (every 4th known area, sorted): 18, 37, 42, 46 = 2,087 pictures, 116 stuck.
- Rule fixed before testing: limit set on the TRAINING areas at 10 % false alarms, then only applied to the unseen areas.

## Unseen areas
| Model | found (recall) | false alarms | AUC |
|---|---|---|---|
| Luanti network as is (no Genshin training) | 0.595 | 0.072 | 0.851 |
| Today's Genshin way eyes as is | 0.810 | 0.072 | 0.950 |
| Luanti network fine-tuned 8 epochs on the training areas | 0.871 | 0.143 (over the 10 % rule) | 0.943 |
| Student 2 (one picture, small CNN), same areas | 0.793 | 0.098 | 0.931 |

## Owner's own marks (eyes check 1), reported once, choose nothing
Pictures from runs of the training areas left out.
| Model | closed right | open right |
|---|---|---|
| Today's way eyes | 28 / 30 | 35 / 36 |
| Luanti fine-tuned | 27 / 30 | 31 / 36 |

## Earlier the same night
- Student 1, walking (`student_walk.py`, Veloren picture network, copy the teacher's turn): held-out turn error 0.081 vs 0.073 for never turning: NOT better; direction of big turns right 0.639. The teacher turns from its map and memory, which the picture barely shows.
- Student 2, every-fifth-run split (`student_stuck.py`): stuck found 0.701, free called free 0.929; owner marks closed 34/49, open 56/62.
- Wall incidents (`wall_incidents/incidents.py` eb3e84f): 173 runs, 480 incidents; straight_ahead_closed_share 0.199; causes: too little written down 192, way off a rock led into the next 188, all three ways closed 48.

## Caveats
- Today's way eyes were trained earlier on Genshin runs that may include these "unseen" areas: their numbers can be optimistic.
- 116 stuck pictures in the unseen areas: small; one split only, no confidence intervals yet.
- Labels are automatic (incident within 2.5 s), not checked by a person.

## Reading
Transfer Luanti -> Genshin is real but partial (AUC 0.851 with zero Genshin data). Fine-tuning raises recall but breaks the false-alarm
rule on unseen areas. Today's way eyes stay best.

Raw report: `.dev-data/learning-lab/eyes-from-luanti/report.json` on the PC (copied below).

```json
{
 "pictures": 11526,
 "stuck": 702,
 "areas_unseen": [
  18,
  37,
  42,
  46
 ],
 "unseen_pictures": 2087,
 "unseen_stuck": 116,
 "device": "cuda",
 "luanti_as_is": {
  "pictures": 2087,
  "not_open": 116,
  "not_open_found": 0.595,
  "open_called_not_open": 0.072,
  "right": 0.91,
  "always_open_right": 0.944,
  "auc": 0.851,
  "limit_from_training_areas": 0.717
 },
 "today_as_is": {
  "pictures": 2087,
  "not_open": 116,
  "not_open_found": 0.81,
  "open_called_not_open": 0.072,
  "right": 0.922,
  "always_open_right": 0.944,
  "auc": 0.95,
  "limit_from_training_areas": 0.394
 },
 "luanti_fine_tuned": {
  "pictures": 2087,
  "not_open": 116,
  "not_open_found": 0.871,
  "open_called_not_open": 0.143,
  "right": 0.858,
  "always_open_right": 0.944,
  "auc": 0.943,
  "limit_from_training_areas": 0.056
 },
 "student2_same_areas": {
  "pictures": 2087,
  "not_open": 116,
  "not_open_found": 0.793,
  "open_called_not_open": 0.098,
  "right": 0.896,
  "always_open_right": 0.944,
  "auc": 0.931,
  "limit_from_training_areas": 0.597
 },
 "owner_marks_today_as_is": {
  "closed": 30,
  "closed_right": 28,
  "open": 36,
  "open_right": 35
 },
 "owner_marks_luanti_fine_tuned": {
  "closed": 30,
  "closed_right": 27,
  "open": 36,
  "open_right": 31
 }
}
```

---

# Run 2, after ChatGPT's review (commit dd4244b)

Changes: runs whose teleport worked have no trusted area (9 of 41 left out entirely); areas split into training / calibration / test;
every threshold set on the calibration areas at a 6 % false-alarm target (except "own limit"); the deployed eyes measured as advice.py
uses them (all networks + mirror); labels recomputed with camera and place interpolated between notes.

Data: 9,549 pictures, 527 stuck. Calibration areas 14, 40, 44 (1,182 pictures, 67 stuck). Test areas 18, 42, 46 (1,826 pictures, 91 stuck).

## Test areas
| Model | found | false alarms | AUC | limit |
|---|---|---|---|---|
| Luanti network as is (no Genshin training) | 0.769 | 0.114 | 0.902 | calibration |
| Today's eyes, one network | 0.857 | 0.058 | 0.953 | calibration |
| **Today's eyes as deployed, own limit 0.342** | **0.934** | **0.085** | **0.968** | its own |
| Today's eyes as deployed, recalibrated | 0.879 | 0.058 | 0.968 | calibration |
| Luanti fine-tuned (training areas only) | 0.824 | 0.108 | 0.942 | calibration |
| Student 2, same areas | 0.495 | 0.044 | 0.880 | calibration |

Owner's marks (pictures from training/calibration runs left out): today's eyes (one network) closed 31/35, open 42/43; Luanti fine-tuned closed 29/35, open 38/43.

## Student 1 with the timing fix
turn scale 46.3 deg (from learned runs only; run 1 had 111 deg from the jumpy labels, so errors are not comparable across runs);
held-out turn error 0.169 vs never turning 0.174: now slightly BETTER than never turning; direction of big turns right 0.717 (run 1: 0.639).

## Reading of run 2
- The deployed eyes meet the proposed targets on these test areas (found >= 85 %, false alarms <= 10 %, AUC >= 0.95) - but they were
  trained earlier on Genshin runs that may include these areas, so this is not yet an independent result.
- Luanti -> Genshin transfer without any Genshin data: AUC 0.902 (run 1: 0.851, the difference is mostly the wrongly-filed runs).
- Fine-tuning from Luanti still does not beat the deployed eyes and stays just over 10 % false alarms.
- Still one split, 91 test positives, no confidence intervals: P1 (grouped folds, area bootstrap) is next.
