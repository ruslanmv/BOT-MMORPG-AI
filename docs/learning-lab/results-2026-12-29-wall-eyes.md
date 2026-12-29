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
