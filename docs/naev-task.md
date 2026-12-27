# Naev: a fighter pilot that learns by practice (rule written 2026-12-27, before any training)

[Naev](https://naev.org) is a free, open-source space game (GPL-3; players on Steam: 81 % positive). Its ships are flown by small Lua
scripts, so our pilot plugs in the official way. Everything runs offline on our own computer; no game file is changed (a private copy
made of links).

**The fight:** two *Lancelot* fighters with the same engine, hull and four Vulcan guns, alone in space. One is flown by our pilot, one by a
pilot of the game. Start distance, place and directions come from the seed. A duel ends when a ship is destroyed, or after 90 seconds.

**What the AI gets:** place, speed, direction and health of both ships, from the game's script interface. Not the picture.

## The rule for the final test
- Opponent: `empire_norun`, the game's pilot that our first version found hardest. Weapons: `vulcan`.
- Seeds **9001-9040**, never used before. Our pilot starts on one side in the odd seeds and on the other side in the even ones.
- **PASS if the learned pilot wins at least 32 of 40, loses at most 4, and wins more than our own pilot without practice** on the same seeds.
  A double knock-out is not a win.
- The game's own pilot also flies our seat once, for comparison. Freeze first (checksum below), one run, no repeats.
- Practice seeds 1000-7999. Choosing between versions: 8001-8040.

A later, harder goal with its own rule: one against two (first version: 0 of 16).

## What we found before training
- **Unfair at first.** Our pilot won 16 of 16, but only from one side. The game gives each faction its own engine and hull and
  random cargo. All of that is now taken off, and both ships are printed at the start (`SHIP …`). After that both sides mirror each other:
  10 wins, 2 double knock-outs and 0 losses from either side.
- Without practice, against six of the game's pilots (12 duels each, same seeds): **54 wins, 18 double knock-outs, 0 losses** of 72.
- The game's cautious pirate pilots rarely finish a duel among themselves (90 seconds, nobody down).
- `libfaketime` runs the game 6 times faster and it still computes every small step (282 against 47 half-seconds in the same time).
  Each running game needs 1.6 GB of memory: not more than three or four at once.

## How it learns
`pilot_duelist.lua` is a simple rule: aim where the enemy will be, keep a distance, fire when a shot can hit. On top sits a small network
(8 inputs, 8 hidden, 3 outputs, 99 numbers) that may shift the aim point, the throttle and the firing angle. With all numbers at zero it
flies exactly like the rule. `train.py` changes the numbers a little, lets each version duel, and keeps the direction that wins more
(an evolution strategy; no pictures, no graphics card).

    python devtools/naev/arena.py --a duelist --b empire_norun --seeds 1-8 --load vulcan --speed 6 --fps 1000
    python devtools/naev/train.py --out .dev-data/naev/p1

## Practice, and the choice (2026-12-27)
44 rounds of 108 duels each, about 65 minutes on 4 processor cores. Won in practice: 57 % in round 1, 96 % in rounds 33-40.
On the duels set aside for choosing (seeds 8001-8040, never used in practice):

| Pilot in our seat | Won | Lost | Both down | Nobody down |
|---|---|---|---|---|
| **With practice** | **40** | 0 | 0 | 0 |
| Without practice | 33 | 0 | 7 | 0 |
| The game's own pilot | 0 | 0 | 0 | 40 |

## Frozen for the final
`pilot.json` `2f71fc3aab3b3218`, `pilot_duelist.lua` `cd2e55aac88bed69`, `duel_start.lua` `8d56fd4989d86cd7` (sha256, first 16). Written down before the final was started.
