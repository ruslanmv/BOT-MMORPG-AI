# Physics as structure

Principle (2026-12-29): physics for what is known (walls stand still, walking speed, gravity, energy, symmetry), learning only for what
is hidden (the terrain not yet touched). Physics saves data only where it removes something the model would otherwise have to learn.

| Idea | What it removes from learning | Status |
|---|---|---|
| Determinism: remember every failed try at (place, direction) | the wall's existence after one touch | proposed; predicts ~0 repeated failures (today 188 "off a rock into the next") |
| Motion model + minimap (Kalman filter) | where she is between minimap reads; "pressed but not moving = blocked" | proposed |
| Stamina as an energy budget before climbing | whether a climb can be finished | proposed (a near-fall on 2026-12-28 would have been avoided) |
| Gravity: fall height before going down | how dangerous a drop is | proposed, for cliff safety |
| Time to contact from picture growth (looming) | early wall warning with zero parameters | tested 2026-12-29: AUC 0.415, failed (camera turns dominate); retry with the camera's own turn subtracted |
| A physical target (time to contact) instead of yes/no | — (same information, same pixel input) | tested 2026-12-29: no clear gain; needs a physical INPUT instead |
| Mirror / rotation symmetry | half or more of the data | in use (mirrored training pictures) |

Details: [physics test 1](../../../learning-lab/math-of-autonomous-play.md#8-first-test-of-physics-needs-less-data-2026-12-29-physics_eyespy).
