# TORCS: an AI driver that learns by practice

TORCS is a free 3D car racing simulator (GPL-2; art under free licences, <https://torcs.sourceforge.net>). It has an official
interface for robot drivers. We never bundle the game (Ubuntu: `apt install torcs`).

## The task
Alone on the track, 3 laps from a standing start, car `car1-trb1`. Score: the total time.
The driver gets what the robot interface gives every driver: its own car's state and the shape of the road. It is a
**hybrid**: a small neural network chooses the racing line and the speed; fixed code turns the wheel and pedals to follow
them. The network starts knowing nothing (all zeros) and learns only by driving on the practice tracks.

## Tracks (split fixed on 2026-12-25, before any training)
The 21 road tracks in alphabetical order, counted from 0. Every number divisible by 3 is a final track.
- **Final (never driven by our AI before the final):** aalborg, brondehach, e-track-2, e-track-6, g-track-1, ole-road-1, street-1
- **Check while designing (no training):** g-track-2, ruudskogen, wheel-1
- **Practice:** alpine-1, alpine-2, corkscrew, e-track-1, e-track-3, e-track-4, eroad, forza, g-track-3, spring, wheel-2

## Rule (fixed before any training)
Opponents, same car, same 3 laps: the game's own drivers bt, olethros, berniw and inferno. PASS when all hold:
1. our AI finishes the 3 laps on all 7 final tracks;
2. on all 7 it is faster than itself before practice (the network with all zeros);
3. on at least 5 of 7 it is faster than at least 3 of the 4 built-in drivers (one that does not finish counts as slower).

The final runs once, after code and weights are frozen (sha256 below). Racing against other cars is not part of this task.

Changed on 2026-12-25 before any training: first the rule said "3 of 6", with lliaw and tita too. The first timing showed that
inferno, lliaw and tita give the same times to the millisecond, so they count as one driver; "3 of 4" is not easier.

## Practice and choice (before the final)
- 190 rounds (20 + 170), 40 drivers each, about 870,000 km on the 11 practice tracks (`practice.py`; log in
  `torcs-results/practice-log.jsonl`). After round 20 the fixed pedal code got one more helper (slow down when sliding wide).
- Later drivers were faster but some had accidents. `choose.py` drove the candidates over the practice and check tracks with
  a little more and less cornering speed; round 140 was the fastest and had 0 accidents in 39 races.
- Frozen: `torcs-results/frozen.json` (sha256 of the driver code, the test scripts and the weights).

## Final test v1 (2026-12-25, run once): **FAIL**
Finished 6 of 7 (needed 7), faster than before practice on 6 of 7 (needed 7), faster than at least 3 of the 4 built-in drivers on
2 of 7 (needed 5). Times for 3 laps in seconds (`torcs-results/final.json`):

| Track | Our AI | Before practice | bt | olethros | berniw | inferno |
|---|---|---|---|---|---|---|
| aalborg | **229.6** | 278.3 | 238.8 | 273.5 | 233.5 | 232.5 |
| brondehach | 248.8 | 302.5 | 270.5 | 251.8 | 247.3 | 246.2 |
| e-track-2 | did not finish | 429.6 | 397.5 | 383.3 | 364.8 | 363.9 |
| e-track-6 | **268.3** | 337.8 | 282.6 | 265.1 | 269.8 | 269.1 |
| g-track-1 | 127.3 | 145.1 | 131.3 | 127.1 | 127.3 | 126.6 |
| ole-road-1 | 377.9 | 380.6 | 368.9 | 419.8 | 356.6 | 355.7 |
| street-1 | 252.1 | 309.2 | 262.2 | 257.6 | 245.4 | 244.6 |

On the 14 design tracks the same driver had no accidents and was 1.3% faster than inferno on average, so it learned those tracks better than
driving in general: 11 practice tracks are too few. Nothing is published. These 7 tracks are now used up as a final test;
we do not look at what happened on them, and a next version needs many more practice tracks and new unseen final tracks.

## Version 2 (rule fixed on 2026-12-25, before its training)
What changes: the driver also gets the road's grip, hills and banking; practice uses 400 generated tracks (`tracks.py`) plus
the 14 design tracks, with other tracks every round; it starts from the v1 weights.

- **Practice:** generated seeds 1-400 and the 14 design tracks. **Check:** generated seeds 5001-5024.
- **Final:** 20 new generated tracks: from seed 9001 up, the first 20 that bt, berniw and inferno can all finish. They are made only
  when the final runs. And the 7 game tracks from the v1 final: this is their **second** use. We know only the times in the
  table above, nobody looked at how the driver failed there, and they are never used for design.
- **Rule**, same laps, car and opponents as before. PASS when all hold:
  1. our AI finishes all 27 tracks;
  2. it is faster than itself before practice (all zeros) on all 27;
  3. it is faster than at least 3 of the 4 built-in drivers on at least 5 of the 7 game tracks and at least 14 of the 20 generated ones.

Design notes during v2 (the rule above did not change): 38 rounds with the v1 idea on generated tracks helped little (3 of 4
drivers beaten on 12 of 24 check tracks), because the driver did not know the best route. Now fixed code works out a smooth
racing line from the track map (idea: R. Coulom's K1999) and knows that tyres cannot brake and turn fully at once; the network
learns the speed, the braking and how far to leave that line, starting from silence again. So "before practice" in rule 2 is
now a driver that already follows this line carefully. The generator was changed once, before any final track existed:
banking may only change by 1 degree in 12 m (before, sudden drops threw every car around).
Later design round (rule unchanged, final not run): on ~700 extra check tracks (seeds 5125-5824) about 1 in 40 was not faster than
before practice, too many for "all 27". The driver now remembers where it lost the road and takes that corner slower on
the next laps, and comes back gently after a spin (both also help the driver "before practice"). That halved the misses.
The learned caution over hilltops costs time on fast tracks, but simply switching it off causes crashes, so practice goes
on with `--hard`: the worst practice tracks every round, and a cost for not being faster than before practice.

Last design round (2026-12-26, final still not run). Two causes were left, both in the fixed code, not in what was learned:
- The learned caution over hilltops also counted on straight roads. Now it counts in corners only.
- After a spin the car swung from full left to full right for up to 40 seconds. Now, once it is slow, it aims for the middle of
  the road, turns less and uses little gas until it is straight again. Doing this at high speed as well caused more crashes (14 misses), so
  it only starts below 12 m/s.

Both changes also help the driver "before practice". Learned part: the average of five late practice rounds (x3), with 10 % less trust in the
tyres. Check on 996 generated tracks (seeds 5325-6324, half of them never used before this round): **all finished**, 984 with at least 3
of 4 built-in drivers beaten, **7 not faster than before practice** (0.7 %). Seeds from 9001 were never generated or looked at.

## Version 2: the one final test, 2026-12-26: FAIL (nothing published)

Run once with the frozen driver (`docs/torcs-results/v2/final.json`).

| Rule | Needed | Result |
|---|---|---|
| Finishes | 27 of 27 | 27 ✅ |
| Faster than itself before practice | 27 of 27 | **26 ❌** (Ole Road 1: 358.1 s, before practice 349.3 s) |
| Beats at least 3 of 4 built-in drivers, game tracks | 5 of 7 | 6 ✅ |
| Beats at least 3 of 4 built-in drivers, new tracks | 14 of 20 | 20 ✅ |

Much better than version 1 (which finished 6 of 7 and beat 3 of 4 on only 2 of 7), but the rule said all 27, and the rule is not
changed after a result. The final tracks are used up: the 7 game tracks have now been seen, so a version 3 needs a new rule
page and new tracks written down before any more practice.

**Lesson:** all checks used generated tracks. They have no road like Ole Road 1, so 996 good check tracks could not warn us. Check tracks
must include every kind of track the final has.

