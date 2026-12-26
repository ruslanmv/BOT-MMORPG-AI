# SuperTuxKart Runnable: design of a new driver model (G02c)

**Status:** **GO** (owner, 2026-12-21: "let's learn how to make runnable SuperTuxKart … then a new video tutorial
of this new version"). This lifts the earlier "no more SuperTuxKart driving retries" rule for this design only.
The minimap input is accepted. Progress is logged at the end of this file.

**Goal:** a 🎮 Runnable SuperTuxKart package: download it, press ▶ Play, and the AI drives the kart by itself
on tracks it never saw. It passes an honest closed-loop test written before the final run. The published watch
model (`autoteach-supertuxkart-karts`, "kart close ahead", 72%) and its tutorial stay exactly as they are.

## 1. Why the two earlier tries failed (docs/g02-supertuxkart-driving.md)

| Lesson | Evidence | What the new design does |
|---|---|---|
| One 3D picture at 224x126 does not show where the road goes next | v1/v2 students: 0-2 of 6 laps, 68-91% off-road | **Two views:** the 3D view + a small **minimap** (what the game's HUD shows a player) |
| Frame accuracy is not driving | v2 had a better F1 and drove worse; the gate kept the wrong student | Students are chosen by a **short closed-loop drive** on validation tracks |
| The student never saw the start or how to get back on the road | Full right lock during the countdown; stuck after leaving the road | **Recovery data from round 1:** countdown frames + injected mistakes (DART) + DAgger |
| No memory: one frame cannot tell speed or turning | Oscillation, overshoot | **4 frames over 0.4 s** (a small temporal head) |
| Too little picture knowledge from ~6,000 pictures | Gate F1 0.57 | **Pretrained encoder** (Smart Base racing / MobileNetV3, frozen at first) |

CarRacing (G05) passed with the same pipeline because its view is top-down. The minimap gives SuperTuxKart
the same top-down view.

## 2. The new driver model: "Kart Pilot"

```
3D view (4 frames, 224x126) ─► pretrained encoder (shared, frozen) ─► 4 x 576 features ─┐
                                                                                       ├─► GRU (128) ─► steer: 7 bins
minimap (64x64, kart in the middle, heading up) ─► tiny CNN (3 conv) ─► 128 features ──┘            (-1 … +1)
```

- **Inputs (player-visible only):** the 3D picture and a minimap. pystk2 renders no HUD, so the minimap is drawn by
  our adapter from the track's centre line and the kart's position and heading, as the real game's minimap shows
  it on screen. No hidden state (no "distance to centre", no next waypoint) goes into the model. This is written
  on the model card.
- **Output:** steering in 7 bins (hard left … hard right). **Speed** uses the same shared rule for every driver,
  teacher included (G02b: throttle below 15 m/s, brake above 19), as in CarRacing. Items and nitro are not used in v1.
- **Size:** about 2.5 M parameters with a frozen encoder; under 10 ms per decision on a 4-core CPU (to be measured,
  limit 50 ms at 10 decisions/s).
- **Code:** a new architecture `kart_pilot` added to `models_pytorch.py` (additive; existing models and bundles are
  untouched), loaded with `weights_only=True` like the others.

## 3. Teacher and data

- **Teacher:** the existing pursuit controller (`stk_drive.py`, reads the track; 20/20 training laps). It only
  labels; it never drives in the final test.
- **Round 0 (seed data):** teacher laps on the 10 training tracks, including the countdown, with **injected
  mistakes**: every 3-6 s the steering is pushed off for 0.5-1.5 s and the teacher's correction is recorded
  (DART). That puts recovery pictures in the very first dataset.
- **Rounds 1-3 (DAgger):** the student drives, the teacher labels every picture, mixed 50/50 with earlier rounds.
  Stop after 3 rounds or when validation stops improving.
- **Splits (by whole track, unchanged from G02):** train = 10 tracks; validation = scotland + volcano_island;
  final test = candela_city, cocoa_temple, snowmountain, xr591, ravenbridge_mansion, sandtrack (seed 77).
  Tracks that crash the game (abyss, alien_signal, mines) stay out.

## 4. How a student is chosen and tested (honest-test process)

1. **AutoTeach gate stays as it is** (frame-level, beats baseline and the previous model). It is not loosened.
2. **New drive check on validation tracks** (dev tool, not an AutoTeach change): 2 tracks x 2 seeds, 1 lap, no
   rescue, shared speed rule. The student with the best mean progress is the one taken to the final test.
3. **Final test, written now, run once:** on the 6 final tracks (seed 77, max 3,000 steps, no rescue):
   **the student finishes ≥ 3 of 6 laps AND its mean progress is ≥ the straight baseline's + 0.25.**
   The same rule as G02b, so the results compare. Baselines: straight, random steering, the teacher
   (for reference only).
4. FAIL → nothing is published; the result and the lesson go into `docs/g02-supertuxkart-driving.md` and
   `docs/lessons-learned.md`.

## 5. From model to ▶ Play (when it passes)

- `play_manifest.json` (play-package.v1, kind runnable, controller **learned**, evidence = the final-test table
  with all baselines, verdict PASS) via `devtools/play/package.py`.
- App player `src/bot_mmorpg/plugins/gameplay/games/supertuxkart.py`: pystk2 adapter (window on screen, minimap
  drawn the same way as in training), the ControlLoop with Stop, and a ready check ("You need the game first" → the
  official website when pystk2 is missing). `supertuxkart` is already on the offline allowlist.
- Model card + evidence video + a Studio clean capture → **public** (SuperTuxKart looks good), the Runnable shelf
  on the website, and the tutorial by AI Video Studio.

## 6. Plan, effort and stop points

| Step | What | Time (CPU sandbox) | Stop if |
|---|---|---|---|
| 0 | Minimap renderer + 4-frame buffer + `kart_pilot` model; unit tests | ~2 h | the minimap cannot be drawn from pystk2 track data |
| 1 | Round 0 data with DART on 10 tracks | ~2 h | the teacher can't recover from injected mistakes |
| 2 | Train + drive check on validation | ~1 h per round | after round 0 + 3 DAgger rounds, validation progress < 0.5 |
| 3 | Final test, once | ~1 h | — (the result is reported either way) |
| 4 | Package, app player, card, video | ~3 h | the final test failed |

Total about 1-2 days of sandbox time, $0. The plan stops early at the first "stop if".

## 7. If it fails again

The fallback is the hybrid racer: a fixed rule drives along the track, and the published "kart close ahead" model
decides when to use items. It is honestly labelled "hybrid: rule drives, AI attacks", with its own pass rule written
before any run.

## 8. What the owner decides

1. **Go for G02c** (this lifts the "no more SuperTuxKart driving retries" rule for this design only)?
2. Is the **minimap** input OK? It is what a player sees on screen, drawn from the track map.

## Progress log

- **Step 0 done (2026-12-21):** `src/bot_mmorpg/plugins/gameplay/kart_pilot.py` (minimap, 4-frame buffer, KartPilot:
  1.2 M parameters, 0.29 M trainable, 13 ms per decision on CPU; hash-checked weights_only load) and
  `devtools/sim_games/stk_pilot.py` (record with DART + countdown, train, drive). Tests: `tests/test_kart_pilot.py`.
  Finding: SuperTuxKart already draws its own small minimap in the corner of the picture; ours is a bigger,
  heading-up copy of the same information.
- **Steps 1-2 done (2026-12-21):** round 0 = 20/20 teacher laps on the 10 training tracks with injected mistakes
  (milder pushes 0.3-0.8 s; recording may use the game's rescue, tests never do): 15,933 steps. Pilot v0 trained
  12 epochs (check accuracy 0.84 on held-out steps).
- **Validation drive check (no rescue, shared speed rule):**

  | Track (seed) | Pilot v0 | Straight |
  |---|---|---|
  | scotland (21) | lap 86.9 s, off-road 0% | stuck 0.03 |
  | volcano_island (21) | lap 144.4 s, off-road 2% | stuck 0.05 |
  | scotland (22) | lap 86.9 s, off-road 0% | stuck 0.03 |
  | volcano_island (22) | lap 147.5 s, off-road 2% | stuck 0.05 |

  4/4 laps (the teacher's validation times were 85.9 s and 138.6 s), so no DAgger round is needed. **Pilot v0 is
  frozen as the student for the final test** (weights sha256 in `pilot_manifest.json`), before any final-test run.
- **Final test, run once (2026-12-21; 6 unseen tracks, seed 77, max 3,000 steps, no rescue, shared speed rule):**

  | Track | **Kart Pilot v0** | Straight | Random | Teacher (reads the track; reference) |
  |---|---|---|---|---|
  | candela_city | 0.168 stuck | 0.168 stuck | 0.155 stuck | 0.224 stuck |
  | cocoa_temple | **lap 86.8 s** | 0.033 stuck | 0.050 stuck | lap 92.3 s |
  | snowmountain | **lap 83.2 s** | 0.120 stuck | 0.192 stuck | lap 82.8 s |
  | xr591 | 0.303 stuck | 0.193 stuck | 0.207 stuck | lap 84.3 s |
  | ravenbridge_mansion | 0.564 stuck | 0.350 stuck | 0.350 stuck | 0.564 stuck |
  | sandtrack | **lap 79.6 s** | 0.269 stuck | 0.043 stuck | lap 82.2 s |
  | **Laps / mean progress** | **3/6 · 0.672** | 0/6 · 0.189 | 0/6 · 0.166 | 4/6 · 0.798 |

  **Verdict: PASS.** The rule (≥ 3 of 6 laps AND mean progress ≥ straight + 0.25 = 0.439) is met: 3 laps (exactly the
  minimum) and 0.672. Honest notes: two tracks (candela_city, ravenbridge_mansion) also stop the teacher; the pilot
  is a little faster than the teacher on two of its three laps. Files: `docs/g02c-results/`. The earlier tries on the
  same tracks: G02 2/6 (with rescues), G02b 0/6.
- **Step 4 done (2026-12-21): published as 🎮 Runnable, public.** `ruslanmv/autoteach-supertuxkart-play` (model card,
  evidence.mp4 = a full lap on snowmountain, play_manifest.json, final-test summaries), approved `--kind runnable
  --audience public` (weights 03fd4eee…, the frozen v0 weights re-saved in the store format; equality checked by
  `devtools/play/stk_play_package.py`). App player `games/supertuxkart.py` registered in `packages.PLAYERS`.
  End-to-end check like a player: store download (approved, Official) → playable (learned) → ▶ Play drove
  snowmountain in a 1280x720 window and finished the lap. Website: Runnable shelf card + store page.
  Next: the new tutorial with AI Video Studio.
- **Tutorial material (2026-12-23):** clean 30 fps capture by `devtools/showcase/stk_clean_capture.py` (the game in
  1/30 s steps, the approved pilot deciding every 3rd frame as in its test): a full lap of snowmountain in 84.5 s,
  passes AI Video Studio's `check-presentation` (150/135). Uploaded to `bot-mmorpg-ai-videos/presentation/` with the
  evidence video; the Studio session has been told. The tutorial itself is made by AI Video Studio and approved by
  the owner.
