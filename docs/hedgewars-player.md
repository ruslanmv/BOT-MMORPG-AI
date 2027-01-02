# Hedgewars: an AI that imagines its shots

Hedgewars 1.0.2 (GPL-2.0, offline): two teams of hedgehogs on an island, one shot per turn. Our [first try in 2026](hedgewars-bazooka-task.md)
learned only the aim of a single shot and failed. This one plays whole games.

## How it works
1. On its turn it imagines about 2,500 shots (bazooka, grenade, mortar) with the game's real laws: gravity, wind, walls, bounces. We measured
   these laws in the game, nobody typed in a table of shots.
2. The best 60 are imagined again with tiny mistakes, to see which ones are safe bets.
3. **A small neural network chooses the shot.** It learns from what its shots really brought: damage, own damage, hedgehogs knocked into the water.
4. It plays with normal controls only: turn, aim, hold fire. It does not walk yet.

It reads the place and health of the hedgehogs, the wind and the land from the game, not from a picture.

## The rule (written 2027-01-02, before any training; three trial games had been played)
- **Opponent:** the game's own player at its **strongest** level. Same weapons for both, 4 against 4, a new random island each game,
  sides and order change. The opponent gets its full real time to think (`pace.c`), although the test runs fast.
- **Islands:** families `practice` and `check` for work, **60 games on the family `final`** (seeds 1 to 60), played once after freezing by hash.
- **The AI passes** if it (1) wins at least **40 of 60**, (2) wins at least as often as the same planner with a plain points rule instead of
  the network, and (3) wins at least 20 more than a player that fires a random imagined shot. A draw is not a win.

## Results
None yet.
