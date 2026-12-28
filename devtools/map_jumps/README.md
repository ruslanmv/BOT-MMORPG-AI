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
