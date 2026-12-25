# G05 — CarRacing: driving from the picture (closed loop)

Written **before** any student was trained or the final test was run.

## Setup
- Game: Gymnasium `CarRacing-v3` (MIT), run through the G04 safe controller
  (`bot_mmorpg.plugins.gameplay`): clamped actions, watchdog, frozen-picture stop, controls
  released on exit, every step recorded with its source. Tool: `devtools/sim_games/cr_drive.py`.
- Episode: 1000 steps (20 s of game time) after the 50-step zoom-in. Score: **share of track
  tiles covered**, laps, and the share of steps with all four wheels on grass.
- Drivers: `teacher` (the recorder's track-following driver, reads the track = privileged),
  `student` (**learned steering** from the 96x84 picture; speed = a shared simple rule, so this
  is hybrid), `straight` and `random` (same speed rule; steering 0 or random every 10 steps).
- Student: 5 steering classes (hard_left, left, straight, right, hard_right) labelled by the
  teacher; teacher data with short steering pushes (recoveries), then at most two DAgger
  rounds (student drives half of the steps, the teacher labels every picture).

## Splits (track seeds)
- train: 100-139 (+ DAgger rounds on 140-179)
- validation: 200-204 (to choose between students; may be used many times)
- **final test: 300-309, run once** with the student chosen on validation.

## Validation baselines (measured before training)
| Driver | Mean track covered | Laps | Grass share |
|---|---|---|---|
| teacher | 0.79 | 0 | 0.00 |
| straight | 0.11 | 0 | 0.60 |
| random | 0.09 | 0 | 0.80 |

## Pass rule (pre-declared)
On the final test tracks the student passes only if **all** hold:
1. mean track covered ≥ straight's + 0.25, and ≥ 0.40;
2. mean grass share ≤ 0.25.
Otherwise it fails and nothing is published as a driver.

## Training (after the rule above was written)
- Teacher data, tracks 100-139: 16,653 pictures. Student v1 (balanced effort): AutoTeach gate
  passed, held-out macro-F1 **0.80** vs 0.09 guessing.
- Validation (200-204): v1 covered **0.58** of the track, grass 0.00 (straight 0.11).
  The first try stopped at step 1: the watchdog caught a 0.5 s first decision (PyTorch
  warm-up). Fixed by warming the model up once at load; the watchdog was not loosened.
- One DAgger round (tracks 140-179, beta 0.5): 17,738 more pictures. Student v2 was
  **rejected by the AutoTeach gate** (0.820 vs v1's 0.834 on the same held-out pictures),
  so v1 stayed the accepted student and went to the final test.

## Final test — run once (tracks 300-309, 1000 steps each)

Track covered (grass share):

| Track | Student v1 | Straight | Random | Teacher |
|---|---|---|---|---|
| 300 | **0.57** (0.00) | 0.07 (0.79) | 0.05 (0.64) | 0.79 (0.00) |
| 301 | **0.57** (0.00) | 0.07 (0.78) | 0.04 (0.90) | 0.77 (0.00) |
| 302 | **0.57** (0.00) | 0.07 (0.78) | 0.01 (0.84) | 0.79 (0.00) |
| 303 | **0.60** (0.00) | 0.07 (0.78) | 0.06 (0.85) | 0.81 (0.00) |
| 304 | **0.59** (0.00) | 0.07 (0.79) | 0.08 (0.74) | 0.81 (0.00) |
| 305 | **0.62** (0.00) | 0.08 (0.79) | 0.02 (0.81) | 0.83 (0.00) |
| 306 | **0.56** (0.00) | 0.06 (0.79) | 0.07 (0.76) | 0.74 (0.00) |
| 307 | **0.49** (0.00) | 0.13 (0.35) | 0.07 (0.75) | 0.65 (0.00) |
| 308 | **0.55** (0.00) | 0.07 (0.79) | 0.12 (0.67) | 0.76 (0.00) |
| 309 | **0.66** (0.00) | 0.15 (0.38) | 0.03 (0.92) | 0.89 (0.00) |
| **Mean** | **0.58 (0.00)** | 0.08 (0.70) | 0.05 (0.79) | 0.79 (0.00) |

All 10 student runs ended normally (no watchdog or refusal).

**Verdict: PASS.** Rule 1: 0.58 ≥ straight 0.08 + 0.25 and ≥ 0.40. Rule 2: grass 0.00 ≤ 0.25.

What this shows: a small model **steers CarRacing from the picture alone** on tracks it never
saw, through the G04 safe controller, staying on the road. Honest limits: speed is a simple
shared rule (not learned), it is slower than the teacher (0.58 vs 0.79 of the track in 20 s,
the teacher speeds up on straights) and no lap is finished in 1000 steps by anyone. Not
published: publishing a driving model needs the owner's OK.

Video: `docs/videos/carracing-ai-steering.mp4` — student v1 on final-test track 301
(19 s, real game speed, 57% of the track covered, never on grass).
Reproduce: `cr_drive.py eval --controller student --bundle <v1 bundle> --seeds 301 --video out.mp4`.

## Next (not done)
- Learn speed too (a second head or gas classes), then a full-lap test with a longer budget.
- LunarLander and Crafter/Miniworld closed-loop tasks with the same adapter (rest of G05).

## LunarLander (written before any LunarLander student was trained, 2026-12-19)

Tool: `devtools/sim_games/lunar_pilot.py` (G04 safe controller). The student sees only a small grey
"motion picture" (the frame now, 2 and 4 steps ago in R/G/B, 150x100), never the state numbers, and
picks one of 4 engines. Teacher: Gymnasium's built-in heuristic autopilot (reads the state).

Splits (flight seeds): train 100-299 (+ at most one DAgger round on 300-399), validation 500-509,
**final test 1000-1019, run once** with the student chosen on validation.

Validation baselines (measured before training, 10 flights): teacher 9 safe landings (8 on the pad),
`noop` 0 (10 crashes), `random` 0 (10 crashes).

**Pass rule (pre-declared):** on the 20 final flights the student lands safely (comes to rest
without crashing) in **≥ 10 of 20** AND at least **8 more** than the better of `noop`/`random`.
Pad landings and the game's return are reported, not part of the rule.

## LunarLander result (2026-12-19): FAIL at validation, final test not used

| Validation flights (seeds 500-509) | Safe landings |
|---|---|
| Teacher (Gymnasium heuristic, reads the state) | 9 / 10 |
| Student v1 (teacher data, seeds 100-299: 20,411 pictures; frame macro-F1 0.57 vs 0.12 baseline, gate passed) | **0 / 10** (10 crashes) |
| Student v2 (+ the one allowed DAgger round, seeds 300-399, beta 0.5; frame macro-F1 0.60) | **0 / 10** (10 crashes) |
| noop / random | 0 / 10 |

The frame gate passed both times, yet the pilot crashed every flight: copying the engine choice
picture by picture is not enough to land. The final test (seeds 1000-1019) was **not run**, so it
stays unused for a better design. Likely causes: the 150x100 grey picture hides the small speed
that decides a soft landing, and a single wrong "main engine off" near the ground is fatal.
Ideas for a later try (new pre-declared rule): give the student the lander's numbers instead of
pixels (like CarRacing's shared speed rule), a lower-resolution crop around the lander, or a
speed-limiting safety rule the student cannot override.

## CarRacing v2 "smooth steering" (rule written 2026-12-24, before any v2 training)
Why: in the v1 video the car wobbles left-right-left. Measured on validation tracks 200-202: v1 reverses its steering
**7 times per 100 steps** (3.5 per second); the root cause is the teacher it copied, which reverses **52 times per 100
steps** (random noise every step + a sharp 5-tiles-ahead rule). Smoothing v1 after the fact only traded wobble for lag
(the calmest setting left the road half the time).
- **v2 teacher** (`cr_drive.py smooth_teacher`, additive; the old teacher is unchanged): aims 6 tiles ahead, gain 2.0,
  eased hands, no per-step noise. On 200-202: covered **0.62**, grass 0, 6 reversals per 100 steps, steering change per
  step **0.013** (old teacher 0.60, 52, 0.100).
- **v2 student:** retrained with the same AutoTeach pipeline on smooth-teacher pictures (tracks 100-139, same short
  pushes off the line for recoveries), in its own data folder `autoteach-carracing_smooth` (new labels, so its own
  lineage; the AutoTeach gate is unchanged). At play time the steering classes are blended by confidence and the
  wheel is eased (`student_smooth`); settings chosen on validation tracks 200-204 only.
- **Final test, run once on new tracks 400-409** (never used before), v2, v1 and straight on the same tracks.
- **Pass only if all hold:** (1) the G05 rule: v2 mean track covered ≥ straight + 0.25 and ≥ 0.40, grass ≤ 0.25;
  (2) **smoother:** v2's reversals per 100 steps ≤ 0.5 × v1's **and** mean steering change per step ≤ 0.6 × v1's;
  (3) **not worse at driving:** v2 mean track covered ≥ 0.9 × v1's.

### v2 design (validation tracks 200-204 only) and freeze — before the final
- 5-position student on smooth labels (macro-F1 0.91): steering change per step 0.058-0.067 vs v1 0.084 (not enough:
  the 5 coarse positions still jump ~0.4). **9-position student** (`carracing_fine`, labels from the teacher's exact
  steering, AutoTeach gate accepted: macro-F1 **0.82** vs 0.03 guessing): plain 0.026, blended 0.020, blended + light
  ease 0.018, all covering 0.60 with no grass (v1 0.58).
- Ease chosen to meet the reversal part of the rule: previous-wheel weight **0.7**, max **0.05** per step, no dead zone:
  covered 0.555, grass 0.009, steering change 0.0225, reversals **4.0** per 100 (v1 7.0 on 200-202). Honest note: the
  smooth teacher itself makes 6.4 micro-reversals per 100 steps (any move > 0.02), so "≤ 0.5 × v1" may fail narrowly;
  the rule stays as written. A report-only count of **visible** reversals (moves ≥ 0.05 per step) is added.
- **Frozen:** model.pth sha256 `94fa7bc1d0815db67fec100d2d70725debf2005b440d9170e0ccd41793e28506`
  (job_669202633916); play-time setting CR_SMOOTH_ALPHA=0.7, CR_SMOOTH_MAX_STEP=0.05, CR_SMOOTH_DEADBAND=0.

### Final test — run once (tracks 400-409, 2026-12-24)

| Track | v2 covered (grass) | v2 reversals / visible | v1 covered | v1 reversals | straight covered |
|---|---|---|---|---|---|
| 400 | 0.69 (0.00) | 4.0 / 1.3 | 0.69 | 8.2 | 0.08 |
| 401 | 0.58 (0.00) | 4.6 / 1.9 | 0.56 | 7.0 | 0.07 |
| 402 | 0.48 (0.01) | 3.0 / 2.2 | 0.58 | 6.3 | 0.12 |
| 403 | 0.59 (0.00) | 4.2 / 1.9 | 0.57 | 6.8 | 0.07 |
| 404 | 0.62 (0.00) | 3.7 / 2.2 | 0.61 | 7.3 | 0.08 |
| 405 | 0.59 (0.00) | 3.7 / 1.4 | 0.58 | 8.3 | 0.07 |
| 406 | 0.64 (0.00) | 4.8 / 1.0 | 0.60 | 7.2 | 0.07 |
| 407 | 0.63 (0.00) | 4.0 / 1.6 | 0.59 | 7.9 | 0.07 |
| 408 | 0.60 (0.00) | 7.1 / 2.9 | 0.59 | 8.4 | 0.07 |
| 409 | 0.54 (0.01) | 3.8 / 2.5 | 0.56 | 6.8 | 0.07 |
| **Mean** | **0.597 (0.003)** | **4.28 / 1.89** | 0.594 | 7.44 | 0.078 |

Steering change per step: v2 **0.0212**, v1 0.0821 (4x calmer). All 30 runs ended normally.

**Verdict by the rule as written: FAIL (narrowly).** (1) ✅ 0.597 ≥ straight 0.078 + 0.25 and ≥ 0.40, grass 0.003 ≤ 0.25.
(2) ❌ reversals 4.28 > 0.5 × v1 7.44 = 3.72; ✅ steering change 0.0212 ≤ 0.6 × 0.0821. (3) ✅ 0.597 ≥ 0.9 × 0.5944.
What it shows: v2 drives as far as v1 with about 4x calmer steering and 4x fewer visible reversals (1.9 vs 7.4 per 100
steps), but it still makes small corrections more often than the rule allowed (the rule asked for fewer reversals
than even the smooth teacher makes). Not published as a PASS; the owner decides on a new video. Tracks 400-409 are now used.

## CarRacing v2, second test: visible wobbles (rule written 2026-12-25, before any run)

The owner asked for a new test that counts only wobbles people can see. The first verdict (FAIL) stays as it is: this is
a new test of the **same frozen v2** (sha256 `94fa7bc1...`, alpha 0.7, max step 0.05, no dead zone), nothing retrained.

- **Visible wobble:** the wheel turns back by at least **0.10** (a tenth of its travel to one side), however many steps
  the swing takes (`cr_drive.py visible_swings`). It replaces the earlier report-only count (single steps >= 0.05),
  which was unfair to v1: v2's wheel is capped at 0.05 per step, so slow wide swings were not counted.
- **Tracks 600-619**, never used before, 20 instead of 10; v2, v1 and straight on the same tracks, run once.
- **Pass only if all hold:** (1) v2 mean track covered >= straight + 0.25 and >= 0.40, grass <= 0.25;
  (2) v2's visible wobbles per 100 steps <= 0.5 x v1's **and** mean steering change per step <= 0.6 x v1's;
  (3) v2 mean track covered >= 0.9 x v1's.
- Only the kind of wobble that is counted changed; every limit is the same as in the first test. We already knew v2's
  results on tracks 400-409 when writing this (not this new count), so it is not a blind rule. The old counts are
  still reported.

### Result (tracks 600-619, run once, 2026-12-25): **PASS, but narrowly**

| Track | v2 covered (grass) | v2 visible wobbles /100 | v1 covered | v1 visible wobbles /100 | straight covered |
|---|---|---|---|---|---|
| 600 | 0.44 (0.04) | 2.9 | 0.55 | 7.6 | 0.11 |
| 601 | 0.49 (0.01) | 2.1 | 0.57 | 5.9 | 0.17 |
| 602 | 0.51 (0.01) | 2.2 | 0.60 | 6.3 | 0.15 |
| 603 | 0.55 (0.01) | 4.5 | 0.58 | 8.0 | 0.07 |
| 604 | 0.59 (0.00) | 4.5 | 0.56 | 7.3 | 0.07 |
| 605 | 0.59 (0.00) | 3.3 | 0.57 | 6.7 | 0.07 |
| 606 | 0.65 (0.00) | 2.9 | 0.62 | 8.0 | 0.08 |
| 607 | 0.64 (0.00) | 5.7 | 0.62 | 7.3 | 0.08 |
| 608 | 0.64 (0.00) | 3.5 | 0.60 | 7.9 | 0.07 |
| 609 | 0.57 (0.01) | 3.6 | 0.58 | 7.3 | 0.07 |
| 610 | 0.59 (0.00) | 3.8 | 0.57 | 8.0 | 0.07 |
| 611 | 0.53 (0.01) | 6.1 | 0.52 | 7.8 | 0.06 |
| 612 | 0.77 (0.00) | 4.0 | 0.72 | 6.8 | 0.09 |
| 613 | 0.62 (0.00) | 2.7 | 0.59 | 7.8 | 0.07 |
| 614 | 0.57 (0.00) | 3.2 | 0.55 | 6.0 | 0.06 |
| 615 | 0.51 (0.00) | 3.0 | 0.54 | 6.6 | 0.07 |
| 616 | 0.60 (0.00) | 3.3 | 0.57 | 7.1 | 0.07 |
| 617 | 0.56 (0.01) | 4.1 | 0.54 | 7.2 | 0.07 |
| 618 | 0.49 (0.01) | 2.0 | 0.58 | 5.8 | 0.18 |
| 619 | 0.62 (0.00) | 3.0 | 0.60 | 7.1 | 0.07 |
| **Mean** | **0.577 (0.005)** | **3.51** | 0.581 | 7.13 | 0.088 |

(1) PASS: 0.577 >= 0.088 + 0.25 and >= 0.40, grass 0.005 <= 0.25. (2) PASS: wobbles 3.51 <= 0.5 x 7.13 = 3.57 (ratio
**0.49**); steering change 0.0207 <= 0.6 x 0.0838 (ratio 0.25). (3) PASS: 0.99 x v1's distance. All 60 runs ended normally.

**How sure is it?** Half the wobbles is right at the limit: redrawing the 20 tracks 5,000 times gives a ratio of
0.44-0.55, at or under 0.5 in 61% of the draws. The simulator also differs a little between repeats. With other sizes for
"visible" (looked at after the verdict, report only) the ratio is 0.62 at 0.05, 0.40 at 0.15, 0.34 at 0.20 and 0.22 at
0.30: v2 clearly removes the big swings and keeps many small ones. Safe to say: "about half as many visible wobbles,
about 4x calmer steering, the same distance". Not safe: "no wobbles". The first test's FAIL stays on record.
The old counts: all reversals 4.55 vs 7.13, single steps >= 0.05 1.71 vs 7.13.

**Published 2026-12-25 (owner approved):** `ruslanmv/autoteach-carracing-smooth` (runnable, dev / test world; v1 stays online).
The app's player reads `controller.smooth_steering` from the package and steers exactly like the tested driver (difference
0.0 on tracks 610 and 611). App v0.3.1 ignores that block and drives it without smoothing. Clips and package:
`devtools/play/carracing_smooth_package.py`. New video requested from AI Video Studio.
