# FooBillard++ · Can a neural player sink the last nine?

This is a private offline skill test. The cue ball and the nine remain.
A pass means pocketing the nine in one stroke without losing the cue ball.
Full racks against an opponent, camera input and the retail desktop game
window are outside this test. Keep the proposed three-rack match as a
separate future target. No public release, video or portfolio credit here.

## Rules fixed before training

Use the original FooBillard++ 3.43~svn170 pool physics, 7 ft table (2.1336 × 1.0668 m), no spin.
Use a small local command-line build, without modifying a running game.
Take the complete shot outcome from that engine. A win requires contact,
a potted nine and no scratch. Score all layouts including difficult cuts.
No resampling a miss, scratch, foul or unfavorable start. Abort and report
an engine failure. Never treat a broken process as an eligible player.

Draw both centers independently in metres, uniformly on
[-0.42, 0.42] × [-0.94, 0.94]. Reject only center distances below 0.20 m.
Give each layout its own deterministic seed. Keep four separate namespaces.

| Split | Layouts | Purpose |
| --- | ---: | --- |
| Practice | User choice | App preview and unscored development |
| Teach | 1,024 | Script demonstrations |
| Check | 128 | Development only |
| Final | 240 | One comparison after freezing the code and student |

A script tries shots on teaching layouts and labels the preferred pocket.
Keep every example, including the teacher's failures. Check the teacher on
the check split before fitting. Require at least 75% clean pots there.
One model scores six candidates using the same two-layer network for each.
Reuse the numerical action scorer and full-batch Adam trainer from the
Crafter pilot. Train on CPU with one fixed initialization, seed 73, 400 updates.
Geometric features come from ball positions and the table. A shared
controller converts a pocket into a cue angle and uses a fixed power.
The student alone chooses the pocket. No shot simulation in its decision,
teacher at runtime, scripted fallback or per-layout lookup.

Compare the student, the teacher, a uniform random pocket (replace network
scores), the nearest pocket and the smallest cut angle on the same layouts
with the same controls. The latter is a diagnostic for what geometry alone
can achieve. Report every score, including any stronger scripted method.

**Pass the narrow task** if the student makes at least 70% clean pots,
beats uniform by at least 25 percentage points and nearest by at least
15 points, with at most 10% scratches. These are absolute differences on
all 240 shots. No existing accepted FooBillard++ model exists to replace.
Require all of these conditions on the check split too before the final.
Freeze the plan, code, engine, lessons and numerical weights by SHA-256
before scoring. A failure stays a failure. Never train on a scored split.

**App check** requires the exported bytes to load in a fresh private Play
root, three completed practice shots (17, 18, 19), visible outcomes and a
successful Stop during another shot. Report pots separately. The app uses
an original tabletop view of the engine trace. Keep the game, teacher,
recordings, keys and executable code out of the model files. A separate
rights review and owner approval are needed before any public release.
