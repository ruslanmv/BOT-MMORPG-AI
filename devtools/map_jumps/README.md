# Reaching new places by jumps on the big map

Asked for by the BOT session, 2026-12-28: after 4 hours she knew 35 waypoints, had been at 12 places, 8 were refused, and jumped back and forth or found nothing new in reach.

`play.py` makes up big maps with BOT's numbers and lets the real `teleport.go` play them (open the map, click, check the panel, jump). `route.py` changes one thing, `Areas.step_towards_new`:
- **today**: one jump ahead; a hop only if it comes nearer to the far waypoint and that one can be clicked from there; each far waypoint once.
- **route**: the shortest way over places she knows to one from which a waypoint nobody has looked at can be clicked, as many jumps as it takes, also if the first one leads away from it; each up to three times.
  Waypoints beside a known place, above all beside the very first one, may be stepping stones too.

Practice, maps 1-60, 40 jumps: new places 23.3 today, **25.5** route, of 26.2 possible; stuck for good with places left on 38 maps today, 10 with route.

## The rule, written before the new maps are played (2026-12-28)
Maps 1001-1200, 40 jumps, once. Route goes to BOT as a patch if
1. it reaches more new places, the 95 % range above 0,
2. it is stuck for good with places left on at most half as many maps as today,
3. after 20 jumps it has not fewer than 0.3 places less: the first hours count most,
4. it never lands where the check said no (the script stops then).
Made up: that the real map looks like this, how often the finder misses a pin, that the name check is always right.

## The test (2026-12-28, maps 1001-1200, 40 jumps, played once): passed
| | New places (25.2 possible) | After 10 jumps | After 20 | Onto known ground | Failed tries | Panels asked a jump | Stuck for good with places left |
|---|---|---|---|---|---|---|---|
| today | 23.0 | 9.5 | 18.0 | 2.5 | 14.4 | 1.46 | 125 of 200 maps |
| **route** | **24.7** | 9.5 | 18.2 | 5.8 | 12.7 | 1.41 | **45** |

1. New places +1.75 (95 % range +1.32 to +2.25), better on 104 maps, worse on 6: yes. 2. 45 against 125: yes. 3. After 20 jumps +0.22 (-0.02 to +0.48): yes. 4. Never landed where the check said no: yes.

**What it does not do:** nothing in the first 10 to 20 jumps; it helps when the easy places are used up. It pays with more jumps over known ground (5.8 instead of 2.5). The failed tries include the last 12 in a row
that end a map, so they say little about a normal hour. "Stuck for good" means 12 failed tries in a row.
Her place on the map (`align`) was checked on the 60 practice maps, 2606 openings: more than 8 pixels wrong in 0.8 %, with few waypoints on the screen, and right again later.

`route.patch` is for `fix/teleport-out-of-rocks` at d31e32e: `step_towards_new`, two new tests, and one changed line of meaning in an old test (a far waypoint is a goal up to three times, not once).
All 25 tests of `test_outdoor_teleport.py` pass with it. Not tried in the game.
