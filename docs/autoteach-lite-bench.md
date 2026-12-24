# AutoTeach Lite architecture benchmark (CarRacing, closed loop)

Written **before** any of these models was trained (2026-12-24). Question from the owner and
`docs/autoteach-lite.md` (next experiment 4): does a small temporal model beat a single-frame model,
and is MobileNetV4 better than MobileNetV3 for our lightweight, CPU-only players?

## Why CarRacing
It runs fast on CPU, it has an honest closed-loop score (how much of a new track the AI drives in 20 s),
and its published single-frame student passed a pre-declared test (0.58 of 10 new tracks, never on
grass). Offline accuracy alone is not enough: we judge each model by **driving new tracks**.

## Variants (all trained from zero, no pretrained weights; Smart Base tests found negative transfer)
| Id | Picture network | Time model | Notes |
|---|---|---|---|
| A | MobileNetV3-Small (576 features) | none (one frame) | control |
| B | MobileNetV3-Small, 576 → 128 projection | causal TCN (kernel 3, dilations 1-2-4, 15-frame view) | AutoTeach Lite proposal |
| C | MobileNetV3-Small, 576 → 128 projection | LSTM (128) | today's temporal style |
| D | MobileNetV4-Conv-Small, → 128 projection | causal TCN (same as B) | newer backbone |

Same data for all (`crd-train` + `crd-dagger1`: 34,391 pictures, 5 steering classes, 96x84), same recipe
(clips of 16 frames in order, Adam 1e-3 with cosine decay, 8 epochs, batch 8 clips, plain
cross-entropy on every frame, no augmentation), 2 training seeds each (1, 2). Recorded frames are every
2nd simulator step, so every variant decides every 2nd step and holds its steering in between; speed
uses the shared speed rule (not learned), exactly as the published student.
At play time the temporal models keep the 128-feature vectors of earlier frames (only the new frame goes
through the picture network).

## Tracks
Validation 200-204 (reported only, no model or epoch is chosen on it). **Test: new tracks 400-419, run
once** after all 8 models are trained. Reference on the same tracks: the published student v1 and
driving straight.

## Rule (decided now)
Score = mean share of the track covered on the 20 test tracks (mean of the 2 seeds), plus grass share.
Latency = median time per decision on **one CPU thread**, batch 1, streaming (with the feature cache).
1. **Temporal helps** if B or C covers ≥ A + 0.05 with grass share not worse than A + 0.05.
2. **TCN is the better time model** if B ≥ C - 0.02 and B's latency ≤ C's latency × 1.2.
3. **MobileNetV4 is worth switching to** if D ≥ B + 0.03 and D's latency ≤ B's latency × 1.2.
Anything else: keep the simpler/faster model. Results are written below whatever they are; the app's
model registry is changed only after a rule says so, and in a separate, tested change.

## How a winner reaches players (owner, 2026-12-24: keep the old base models; change the default only later)
Standard champion/challenger practice; nothing is removed at any step.
1. **Keep everything.** Today's architectures (`efficientnet_lstm`, `efficientnet_simple`, `mobilenet_v3`, …) and the
   default stay in the app's model registry. Every published model keeps loading exactly as now (their bundles and
   plan hashes do not change).
2. **Add, do not replace.** A winning variant is added as a new registry name (e.g. `mobilenet_v3_tcn`), with
   tests that old bundles and plans are untouched, and a model card that says which architecture it is.
3. **Offline evidence first** (this benchmark): fixed data, pre-declared rule, 2+ seeds, closed-loop test on new
   tracks, latency on one CPU thread. Then **a second game** (another genre) must agree before any wider use.
4. **Opt-in.** Players can pick the new architecture in Train Brain's advanced options; the default stays.
5. **Shadow / canary.** New official models are trained with both the champion and the challenger; the
   AutoTeach gate keeps whichever beats the other on fresh data (the gate is never loosened).
6. **Default switch only with the owner's OK**, after it has won on several games; one-click rollback (the old
   default stays in the registry and in the app forever).

## Results (2026-12-24, test tracks 400-419 run once)
| Variant | Track covered (seed 1, seed 2) | Mean | Grass | Median ms / decision (1 thread) | Parameters |
|---|---|---|---|---|---|
| A MobileNetV3-Small, one frame | 0.5756, 0.5752 | **0.575** | 0.00 | 5.0 | 0.93 M |
| B MobileNetV3-Small + causal TCN | 0.5763, 0.5769 | **0.577** | 0.00 | 4.3 | 1.15 M |
| C MobileNetV3-Small + LSTM | 0.5777, 0.5755 | **0.577** | 0.00 | 5.7 | 1.13 M |
| D MobileNetV4-Conv-Small + causal TCN | 0.5755, 0.5770 | **0.576** | 0.00 | 9.5 | 2.81 M |
| Reference: published student v1 (one frame) | 0.5842 | 0.584 | 0.00 | | |
| Reference: driving straight | 0.0783 | 0.078 | 0.73 | | |
Validation 200-204 (reported only): all 8 models 0.569-0.576, grass 0. Every test run ended normally ("done").

**Verdicts by the rule:**
1. Temporal helps: **no** (B/C +0.001 over A, needed +0.05).
2. TCN is the better time model: **yes** (B = C on the track, and faster: 4.3 vs 5.7 ms).
3. MobileNetV4 worth switching to: **no** (no gain, and 2.2x slower than B on one CPU thread).
So nothing changes in the app: the current default stays. If a game needs memory of earlier frames, the
time model to add is the causal TCN, not the LSTM; MobileNetV4-Conv-Small stays out for CPU players.

**What this test could not show (ceiling effect):** with the shared speed rule (30 km/h), any driver that
stays on the road covers about 0.58 of a track in 20 s, so the score measures "stays on the road", which
every model already does. The next benchmark must make steering quality matter: a pre-declared harder
test (e.g. a higher target speed where late or jittery steering leaves the road, and/or a game where the
answer depends on motion, like SuperTuxKart's Kart Pilot), written before it is run.
Data: `.dev-data/sims/bench/` (models, train logs, per-track events). Harness: `devtools/sim_games/arch_bench.py`.

## Harder test v2 (written 2026-12-24, before any benchmark model drove at this speed)
**Why:** the first test saturated (any car that stays on the road covers ~0.58). **Headroom check, references only**
(the published student v1 on validation tracks 200-204, no benchmark model used): 30 km/h 0.58 (grass 0.00),
45 km/h 0.81 (0.00), **60 km/h 0.36 (grass 0.55)**, 75 km/h 0.24 (0.73). At 60 km/h late or jittery steering leaves
the road, and a perfect driver would cover about 1.0, so better steering *can* score higher.

**Setup:** the same 8 trained models (no retraining; all were trained on the same 30 km/h data, so this tests how
well each steers when things happen faster), speed rule target **60 km/h** (`CR_TARGET_KMH=60`), decisions every 2nd
step as before. Validation 200-204 reported only; **test: new tracks 500-519, run once**, every process on 1 CPU
thread, at most 4 at a time; the published student v1 runs alone as the reference.

**Rule v2:** score = mean track covered on the 20 test tracks (mean of 2 seeds); grass share reported.
1. **Temporal helps at speed** if B or C ≥ A + 0.05.
2. **TCN is the better time model** if B ≥ C - 0.02 and B's latency ≤ C's × 1.2 (latencies from above).
3. **MobileNetV4 is worth it** if D ≥ B + 0.03 and D's latency ≤ B's × 1.2.
A pass here is still offline evidence on one game: the rollout policy above applies (a second game must agree, then
opt-in; the default stays).

### Harder test v2 results (2026-12-24, test tracks 500-519 at 60 km/h, run once; every run ended "done")
| Variant | Track covered (seed 1, seed 2) | Mean | Grass |
|---|---|---|---|
| A MobileNetV3-Small, one frame | 0.3411, 0.3452 | **0.343** | 0.59 |
| B MobileNetV3-Small + causal TCN | 0.3218, 0.3246 | **0.323** | 0.60 |
| C MobileNetV3-Small + LSTM | 0.3374, 0.3235 | **0.331** | 0.62 |
| D MobileNetV4-Conv-Small + causal TCN | 0.3244, 0.3317 | **0.328** | 0.62 |
| Reference: published student v1 (one frame, decides **every** step) | 0.3945 | 0.395 | 0.55 |
Validation 200-204 at 60 km/h (reported only): all 8 models 0.26-0.33, grass 0.58-0.72.

**Verdicts by rule v2:** 1. temporal helps at speed: **no** (B -0.020, C -0.013 vs A). 2. TCN better time model: **yes
by the rule** (B within 0.02 of C, and faster), though both are slightly below one frame here. 3. MobileNetV4: **no**.
**Conclusion: keep today's single-frame default. Nothing changes in the app.**

**What we learned (hypotheses, to test next, not facts):**
- The published student, the same kind of network, beat all 8 by +0.05. Its one clear difference: it decides
  **every** step, the benchmark models every 2nd step. At speed, **deciding more often beat remembering more frames**.
- All models learned from 30 km/h driving; at 60 km/h things move twice as far between frames, so the motion the
  temporal models learned no longer matches, which can make memory hurt rather than help.
- A fair test of memory needs training data recorded at the test speed (or a game where the answer truly depends on
  motion, e.g. SuperTuxKart's Kart Pilot), with the decision rate equal for all variants. Pre-declare it first.

## Fair memory test v3: stopped at the headroom check (2026-12-24)
Plan: record teacher data at the test speed (teacher steering + the speed rule, new `record --speed-rule`), every
step, all variants deciding every step. **Headroom check first (references only, validation 200-204, each run alone):**
| Speed | Teacher steering + speed rule (`teacher_rule`) | Published single-frame student |
|---|---|---|
| 50 km/h | 0.724 (grass 0.11) | 0.750 (grass 0.08) |
| 55 km/h | 0.537 (grass 0.40) | 0.524 (grass 0.34) |
| 60 km/h | 0.341 (grass 0.63) | 0.356 (grass 0.55) |
**The single-frame student already matches its teacher at every speed.** A student that learns by copying cannot beat
its teacher, so in CarRacing there is no room for memory to add anything; the test would only reproduce a tie, and it
was not run (no models trained, no test tracks used). This also explains v2: at 60 km/h all models were already at the
teacher's level.
**Where a fair memory test has room:** a game where single-frame students fall clearly short of their teacher and the
answer depends on motion, e.g. MetaDrive (best single-frame pilot 0.28 route completion vs the 0.59 its rule needs,
in traffic) or the SuperTuxKart Kart Pilot. Same method: headroom check, rule first, same data and decision rate.
