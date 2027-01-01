# Route A walking trial

## Rules set before the trial

Use the saved route A from the owner’s preview in main-area1. Do not
reselect a more convenient route. Restore the party first and verify
each slot at 98% or above, the same attended threshold as the camp
trial. No video or frame archive. Use the existing PC helper, verified
walking HUD, north-up minimap and survival controller. Combat and health
take priority. Stop on lost control, unsafe terrain or a persistent loss
of position. No normal wandering, item interactions or teleporting
during the trial.

The party had respawned at a different location. Keep any trip to the
line separate from the timed test. The timer starts on the line within
five pixels of an endpoint. If starting at the far endpoint, walk the
reverse leg first. Repeat on the same line in alternating directions for
300 seconds. A leg counts only when the follower advances through the
line and the character is observed within four pixels of the opposite
endpoint. Report directions separately.

For a pass, require 300 s, at least one complete forward leg, at least
90% of valid walking samples within five minimap pixels of the original
line, no fall, no handoff, no climb and no period of 10 seconds of
walking without at least two pixels of forward progress. Report even
temporary stalls, missing fixes and safety interruptions separately.
Do not count combat as walking or use a state change to infer arrival.

Before live input, check simulated forward and reverse travel, rejection
of wrong starts, route drift, false arrivals, stale frames and blocked
paths. Run the existing 560 safety scenarios with no losses, false wins,
unsafe endings, unsafe resumptions or errors and at most 136 handoffs.

## Frozen revision

Local SHA-256 `9a35f998df1627146db4892b71b56f8b797ce53196bdf10d906aa3e15573d9f4`.
Concatenate the raw files in the following order relative to devtools,
then append the private guidance.json from .dev-data/trail-navigator.

    outdoor_map/road_trial.py outdoor_map/trail_navigator.py
    outdoor_map/drive_explore.py outdoor_map/explore_live.py
    outdoor_map/memory.py outdoor_map/register.py outdoor_map/bigmap.py
    survival/engine.py survival/supervisor.py survival/team.py combat/focus.py

All 26 route tests passed. A synthetic one-pixel step every half second
from each end of the 97-point line produced seven alternating legs in
each simulation. No result from those simulations counts toward live
performance.

The preflight at the north end did not authorize the first requested
diagonal. Its water score was above 0.2. No timed trial had started.
For the second revision, retain the same terrain checks and pass rules.
Permit another keyboard direction only if it is dry, moves closer to
the upcoming line and stays within five pixels. Test both a valid
alternative and an unsafe detour. Repeat the published safety checks.

Timed trial revision, same hash order, SHA-256
`6b91478603d3d52dbab66f87cbaf89fc521b68eae275fd6ae360a2d4a69737b1`.
27 route tests passed.

The first launch stopped safely at 0.77 s without a crossing. Water
blocked a perpendicular correction toward the nearest point. The
controller was aiming at the side of the line even though the road
ahead led away from the lake. The launch failed. Keep the same gates
for a fresh run after fixing this. Test a forward-looking rejoin,
with keys released during any wait for a dry direction.

Rejoin revision, same file order, SHA-256
`75d40742676383338862611acb140bba99372d7c88fb5e6cd39dfde548bd4bc1`.
All 28 route tests passed.

The second launch failed at 75.89 s. It followed the reverse leg to
index 90 of 96 before a threat. All 110 walking observations were
within 5 pixels, maximum 3.45. No stalls, climbs, losses or takeover.
The guard moved away from an unseen enemy. The navigator compared
against its old pre-combat position and stopped on a reported jump.
Two independent post-run observations placed the party back on the
line near index 52 of the forward leg.

Before attempting the requested full duration on the integration fix,
require a test that an interrupted leg earns no credit, a return outside
the corridor is refused, and subsequent complete legs still count.
Keep updating position during survival and require two agreeing fresh
fixes before heading away from danger. Retain the same position jump
limit and the original pass rules.

Survival handoff revision, same file order, SHA-256
`bcb79368f8f6820b8a2780cbd3ff7d85e4358194edd308563d8d1fb69b3bb229`.
All 29 navigation tests passed.

The handoff revision ended safely at 95.4 s, outside the corridor
after combat. All 104 walking samples were within 2.2 pixels and
there were no stalls or losses. The two sightings were at (-128.67,
-82.74) and (-128.41, -82.85). After escaping, the character was
39 pixels beyond the south end. No complete leg.

## Five-minute test with the known danger marked

Use the midpoint (-128.54, -82.8) as a directional danger marker
with an 11-pixel buffer. A dry way back along the original line can
also be taken after three seconds without a safe heading by water.
No new path. Test that moving away never triggers another reversal
and partial returns never count as full crossings. Keep all existing
tests and pass thresholds. A successful patrol of the clear section
cannot establish a complete endpoint-to-endpoint pass.

Frozen SHA-256 `b82c8ee435bec3161059b210bfcc4e3a24fb6d6c1e5f69813cd8765f638f2c07`
in the same order. All 30 route tests passed.

## Result on 2026-12-31

**Partial success. The full route did not pass.** The safety replay
passed all 560 scenarios with 135 handoffs and zero safety failures.
The live controller followed the line for 300.17 s without getting
stuck. It turned early on every approach to the danger marker.

| Live measurement | Result |
|---|---:|
| Valid walking samples within 5 minimap pixels | 957 of 957 |
| Median, 95th percentile and maximum distance | 0.56, 1.27 and 3.29 px |
| Longest interval without two points of progress | 2.19 s |
| Stalls of 10 s or more, climbs, deaths, handoffs | 0 each |
| Holds for unclear walking screen | 2 |
| Largest interval between movement samples | 0.67 s |
| Early turns for danger | 5 |
| Returns to north end after partial legs | 5 |
| Complete legs in either direction | 0 |

The measured positions project onto indices 18 through 95 of the 97
saved points. The distance between these indices along the planned
line is 80.7 of 101.4 pixels, about 79.6%. This measures the span of
the route reached, not new map discovery. The closest recorded
positions were 13.92 pixels from the south end and 0.61 from the north.
The visible line in the preview includes a short approach to the first
recorded trail point. Distances here refer to the recorded trail.

The first observed party state before this work was a defeat screen.
When checked again the party had already respawned at about 35%.
The team was healed before the trial. The final readings were 99.3%,
100%, 98% and 100%. The helper reported the walker idle. The world
map was opened after the trial. No video or frame archive was made.

The remaining problem is the south approach. Check a verified detour
or a guarded encounter there separately before claiming an end-to-end
pass. The three early stops above remain failures.
