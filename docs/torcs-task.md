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
