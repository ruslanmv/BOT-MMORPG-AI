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

## The final test: PASS (2026-12-27, run once)
Seeds 9001-9040, never used before. The checksums were the same before and after.

| Pilot in our seat | Won | Lost | Both down | Nobody down |
|---|---|---|---|---|
| **With practice** | **40 of 40** | 0 | 0 | 0 |
| Without practice | 33 | 0 | 7 | 0 |
| The game's own pilot | 0 | 0 | 0 | 40 |

Needed: at least 32 wins, at most 4 losses, and more wins than without practice. All three hold. It wins from both sides (20 of 20 each) and
keeps more of its own health when it wins (43 % against 24 %).

**Read it honestly:**
- Our hand-written rule was already good (33 of 40). Practice removed the double knock-outs.
- One opponent, one ship, one weapon. It says nothing about other ships, groups or trade.
- The game's own pilot is careful: against a copy of itself nobody goes down in 90 seconds. So this opponent is not very aggressive.
- The pilot reads numbers from the game's script interface, not the picture.
- 33 wins and 7 double knock-outs came out twice (choice and final). Checked: different seeds, no duel is the same.

Every duel: `docs/naev-results/final.jsonl`. Again: `python devtools/naev/compare.py --net devtools/naev/pilot.json --seeds 9001-9040 --out x.jsonl`

Next: a video with full graphics for the Studio, then one against two (own rule first).

## Filming list (from the AI Video Studio, 2026-12-27; not filmed yet)
- Duels to film: **9008 without and with practice, same camera** (both destroyed at 13.0 s, then a win at 15.5 s); 9032 with practice (closest
  win, 16 % health left); 9037 and 9016 with practice; spare: 9022 without practice; 20 s of the game's own pilot against its copy.
- Each one in full, 3 s before the start and 4 s after the explosion.
- 1920x1080 (at least 1280x720), real 30 fps, no overlay, both ships visible and large. **Calm camera**: between the ships if possible, no
  shake, slow or no zoom.
- Events per picture: time, position and health of both ships, shots, hits, explosion, and the network's three outputs if possible.
- If a filmed duel ends differently from the scored one, tell the Studio, so the video can say so.
