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

## Results
(filled in after the run)
