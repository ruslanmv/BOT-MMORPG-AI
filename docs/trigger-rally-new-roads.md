# Trigger Rally: can the AI drive roads it has never seen?

The [first driver](trigger-rally-student.md) passed 10 of 10 on one known, easy road. This test asks the
harder question. Everything runs in the game's own physics, without a window, in our sandbox.

## The rule (written before the final)

- **Roads:** every original road the program can load. Left out: several laps, no road map, no surface map
  or another picture format. The list and the reasons are in `roads.py`.
- **Split by folder name only** (SHA-256), before any driving: one third **final**, a quarter of the rest
  **check**, the others **practice**. The old road (Warm Up) counts as spent. Roads that share a map folder
  always stay together.
- **A pass** = every checkpoint in order, no reset, inside the game's own time limit, with the game's
  penalty of 2.5 s for each second off the road.
- **Backing out:** if the car stands still for 1.5 s, a fixed helper presses the game's reverse key for
  1.6 s. It is scripted, and every driver in the test gets the same helper.
- **The final runs once**, one lap on each final road, after the driver and all code are frozen by hash.
- **The AI passes the test** if it beats the old driver and the same-size untrained network by at least
  half of the roads, and is not worse than the rule-based teacher by more than two roads.

## What we learned on the practice roads

1. **The old driver passes 0 of 23 new roads.** Warm Up needs 12 m/s on average, most others 20 to 30. It
   drives 14.
2. **The little kit car is too weak.** At full gas it stops on normal hills. The time limits are made for the
   rally cars that players unlock.
3. **Our planned line was wrong on some roads.** Checkpoints with driving notes do not count in the game, but
   they show the intended road. Using them as guide points and avoiding steep ground took the rule-based
   teacher from about 1 in 20 to 4 of 21 roads before any tuning.
4. **Look where it fails, not only how often (2027-01-02).** Our planned line passed checkpoints at 22 to 24 m, and the game counts them
   within 30 m. A small slip lost a checkpoint, and with it the whole road. The line now stays 13 to 16 m away.
5. **The network braked to a stop in front of hard places and stayed there.** Now it always gets gas below 4 m/s. It is a fixed limit on
   the pedals, part of the driver and the same in practice and test.
