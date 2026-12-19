# SuperTuxKart "kart close" truth rule: does height matter? (handoff 6.2)

Hypothesis from the AI Video Studio session: `stk_run.karts_around()` uses only x/z, so on
multi-level tracks a kart on another level could count as "ahead" (the game says "kart close"
while no kart is visible, e.g. Cocoa Temple).

**Measured 2026-12-18** (pystk2, 8 karts, game AI driving, seed 7, 1500 steps per track, every 2nd
step after the countdown): the same rule run twice, once as today (x/z) and once ignoring karts more
than 3 m above or below ours.

| Track | Frames | "kart close" today | of those, only because of a kart > 3 m up/down | not-scored → clear |
|---|---|---|---|---|
| cocoa_temple | 721 | 151 | 5 | 15 |
| ravenbridge_mansion | 721 | 146 | 2 | 13 |
| xr591 | 721 | 170 | 4 | 9 |
| candela_city | 721 | 98 | 0 | 0 |
| snowmountain | 721 | 283 | 2 | 0 |
| sandtrack | 721 | 373 | 0 | 46 |
| **All** | 4326 | 1221 | **13 (1.1%)** | 83 |

**Conclusion:** the effect exists but is small: about 1 in 100 "kart close" labels comes from a kart
at a different height, and some of those are karts on a slope, not on another level. It does not
explain most "kart close with no kart visible" moments (those are more likely karts hidden behind
walls or corners within 12 m, which the rule also counts). Adding a height check would mainly turn
some left-out frames into "clear".

**Not changed:** the training rule and the published model stay as they are. A change would need a
new recording, the AutoTeach gate, a fresh test and the owner's approval. Script:
the check is a few lines on top of `stk_run.karts_around` / `kart_scene` (both unmodified).
