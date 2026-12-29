# Research log (append only, newest at the bottom)

### 2026-12-28 · PC · Wall eyes, check 1 (straight ahead), marked by the owner
- Hypothesis: the Genshin way eyes tell open from closed straight ahead.
- Method: looked_at.py, 120 pictures from 53 runs, owner marks without the key; rule 40/50 each.
- Result: closed 44/50, open 49/50 — passed. Side check (part 2) picked (112 pictures, 28 runs) but not marked: no more human labelling.
- Conclusion: straight ahead confirmed; steering stays off until the sides are checked.

### 2026-12-28 · PC · Wall incidents: causes
- Method: wall_incidents/incidents.py and chains.py over 173 runs (480 incidents, 28 with recordings).
- Result: too little written down 192; the way off a rock led into the next 188; all three ways closed 48; straight ahead alone says
  closed in 19.9 % of looks.
- Conclusion: most failures are repeats near the same rock — a memory problem, not an eyes problem (see math, determinism).

### 2026-12-28 · PC · Feature dataset from run videos
- Method: learning_lab/video_features.py: 2 frames/s laid over the run notes; labels keys/way/camera/at/health/walking/moved_2s/stuck_2s/new_square_5s.
- Result: 41 runs, 12,751 frames, 702 stuck (42 runs left out: video did not fit notes 32, too few notes 10); private dataset, no videos.

### 2026-12-28/29 · PC · Student 1 (walking copies the teacher's turn)
- Result: first not better than never turning (0.081 vs 0.073); after interpolating labels between notes slightly better (0.169 vs 0.174), big turns right 0.717.
- Conclusion: the teacher turns from its map; the student should learn local control toward a given goal, not the planner.

### 2026-12-29 · PC + ChatGPT review · Wall eyes from the Luanti network, run 1 and run 2
- Run 1 flaws found by ChatGPT: area from the log's last line (wrong after a teleport, 8-9 runs), threshold from training areas, only one
  network of the deployed eyes, labels misaligned in time. All fixed (dd4244b) with regression tests.
- Run 2 (test areas 18/42/46, calibration 6 %): deployed eyes found 0.934 false 0.085 AUC 0.968; Luanti as is AUC 0.902; Luanti
  fine-tuned 0.824/0.108/0.942; student 2 0.495/0.044/0.880.
- Conclusion: the deployed eyes meet the targets on these areas (may have seen them before); Luanti -> Genshin transfer is real.

### 2026-12-29 · PC · Generalist pre-training (BASALT, then OpenAI VPT)
- Our small walker on 55 BASALT FindCave recordings: not better than never turning (0.158 vs 0.128).
- VPT foundation model zero-shot on the same unseen recordings: forward like the player 0.927, clear turns same way 0.632 (small net 0.558).
- VPT as frozen eyes for Genshin walls: AUC 0.931 vs 0.853 for the same network untrained (deployed Genshin eyes 0.968).
- Conclusion: large pre-training transfers across games; our own small models need far more data to learn the same.

### 2026-12-29 · PC · Mathematics of autonomous play
- Result: general game playing is a POMDP (not solvable in general); our goal is solvable with determinism + minimap + locality
  (online graph exploration). Prediction: repeated failures at the same (place, direction) should be ~0.

### 2026-12-29 · PC · Physics test 1: does a physical target need less data?
- Method: physics_eyes.py, same areas and rule; time to contact vs yes/no on 10/25/50/100 % of 23 training runs; looming without learning.
- Result: AUC yes/no 0.893/0.724/0.794/0.935, time to contact 0.844/0.737/0.846/0.899; looming 0.415.
- Conclusion: not confirmed (noisy, one seed). A physical target from the same labels does not cut the model's freedom; a physical
  input would. Looming needs the camera's own turn subtracted.
