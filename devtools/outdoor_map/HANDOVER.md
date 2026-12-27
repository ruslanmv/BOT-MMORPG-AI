# Handover to the session on the Windows PC (2026-12-27)

The owner gave PR #417 (milestones 1–3) to you, all of it. Branch: `feature/outdoor-map`. Nothing is scored yet.

| File | State |
|---|---|
| `protocol.md` | rules, written before any run. Keep them; changes go under "Changes" with a reason |
| `recording.py` | written, **not tested** (format, five-second blocks, old-picture check, real gaps) |
| `synth.py` | works: made-up area with roads, a bridge, two places that look alike, one-way drop, fights, mist, teleport |
| `calibrate.py` | tried on made-up pictures: circle found within 2 pixels at five sizes; 160x90 is refused |
| `register.py` | tried: a 10-pixel step is measured to about 1 pixel; a camera spin gives a move of 0.4 pixel |
| `mapper.py` `build()` | area 1: 6554 pictures, never lost, error 0.3 pixels (largest 1.0), 53 s on 4 busy cores |
| `mapper.py` `Mapper` | the three strategies are written but have **never been run** |
| replay, scoring, benchmark, videos, tests | missing |

## Next
1. Tests first: spin in place, look-alike places, one-way drop, waves, hidden minimap, bridge levels, focus loss, defeat,
   teleport, save and load, and "changed answers do not change any decision".
2. `replay.py` + `score.py`, develop on areas 1–199, freeze (config hash + file hashes), then areas 9001–9010 **once**.
3. Table per group, JSONL log per trial, failures written down, demonstration videos from the made-up area.
4. Real recordings: size, readable minimap, calibration confirmed by the owner. They stay on the PC.

## Known weak points, please look here first
- **Gate 4 may be impossible.** `continuous` and `temporary` track in the same way, so they may give the same advice and
  differ only in wrong links. If so, report exactly that. Do not weaken `continuous` to get a difference.
- **The mix of trials decides the average.** Where a place is unique, `freeze` can find it again without tracking.
- 16 of 20 is a small sample: its 95% interval is about 58–92%.
- Levels in the survey come from the person who walked. The mapper does not discover them.
- With `turning=True` (map turns with the camera) only the matching was tried, not `build()`.
- `freeze` compares every tile once its circle is large: measure the time per picture.
