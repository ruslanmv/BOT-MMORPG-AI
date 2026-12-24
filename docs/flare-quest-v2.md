# Flare v2 — teach a journey once, the AI repeats it alone (rule written 2026-12-24, before any agent exists)

Owner's request: "teach once how to do a quest and the AI must reproduce the full quest alone". Flare (free, GPL; art
CC-BY-SA) is the existing test world; v1 only *recognises* screens (`autoteach-flare-screens`).

## The mission
**Journey to Perdition Harbor:** from the start of a new game on *Arrival*, walk to the exit to the *River Trail*
(tile 38,34), cross the River Trail (80 tiles wide) to its east exit (tile 78,25), arrive in *Perdition Harbor*.
- **Finish line from the game's own state:** Flare writes the current map into the save file (`avatar.txt`, `spawn=`)
  on every map change. Probe (2026-12-24): holding S 4 s then D 4 s took the character out of Arrival and the save
  read `spawn=maps/river_trail.txt,7,5`. Success = the save reads `maps/perdition_harbor.txt` within **4 minutes**.
- Legs (reported): reached River Trail; reached Perdition Harbor.

## Teach once, repeat alone
- **Teach:** one demonstration of the whole journey, recorded as pictures + keys (the app's "I'm the teacher" format,
  10 pictures/s). In this sandbox the demonstration is driven once by hand (keys chosen while watching the screen),
  as a player would; it is never edited afterwards.
- **Repeat:** "visual teach and repeat": at each step the agent compares the current picture with the lesson's
  pictures near its current place in the lesson (a small window that only moves forward), picks the best match,
  presses the keys the teacher pressed there, and moves its place forward. Pictures only (no positions or game data).
- **Baselines:** `replay` (the lesson's keys pressed blindly by the clock, from the same start) and `random`
  (a random direction key every second).

## Test (run once, after the agent is frozen)
- **10 fresh starts** (new game state each time; different start delays of 0-3 s and the game's own randomness).
- **Pass:** the agent reaches Perdition Harbor in **≥ 8 of 10** starts **and** more often than `replay` and `random`.
- Honest limits stated up front: one route on fixed maps (no generalisation to other maps claimed); fights are not
  part of the lesson (if enemies block the way, that counts as a failure).
