# Zero-K: can our bot survive waves of aliens?

Started 2026-12-26 by the AI Video Studio session (agreed with BOT: this game is worked on there). Dev only.

[Zero-K](https://zero-k.info/) is a free robot strategy game (code GPL-2.0 or later). It has a survival mode: waves of aliens attack
the base, stronger every minute, and after about an hour a queen comes. All matches are local and offline, one computer player
against the game's own waves. Nothing goes online and no account is used.

## Our bot

`devtools/zerok_survivor/survivor.lua` plays as a normal player through the game's local add-ons ("widgets"). It sees only what
a player sees. It builds mines, power, builders and guns, mostly on the side the aliens come from.

It is a program with rules, not a neural network. About 17 numbers in it (how many guns of each type, how far out, how much power,
...) can be improved by practice. Honest label: **"our own bot: rules + numbers learned from practice"**.

## Rule for the final test (written before any practice, 2026-12-26)

- Level: the game's **Chicken: Normal**. Map: TitanDuel 2.2. Practice uses only seeds 1-99 and 1000-1999.
- Freeze: the sha256 of `survivor.lua` and of the numbers file is written here before the final.
- Final, once: seeds **5001-5010**, at most **30 game minutes** each. The commander's team is still alive at 30:00 = survived.
  A broken match (no result) is repeated once with the same seed and reported.
- Comparison on the same seeds: CAI, the AI that ships with the game.
- **PASS if our bot survives at least 6 of 10, and more than CAI.**
- The result is published as it is, also when it fails. Surviving 30 minutes is not winning: the queen comes later. We say so.

## Log

- 2026-12-26: Zero-K v1.14.12.6 runs without a graphics card (engine 2026.09.03): 6 game minutes in 22 seconds, about 4.6-4.9 GB of
  memory, so at most two matches at a time.
- CAI on Normal, seeds 12-15: overrun after 10.9, 30.0, 7.4 and 7.5 minutes. On Hard once: 5.8 minutes.
- Our first version: too few guns when the first wave came at minute 3; a third of the mines lost by minute 4, then no metal left.
- What practice taught us so far (Normal, 3-4 practice seeds each, average minutes survived, 30 at most):
  - first version 9.6; it built 36 solar panels where about 10 are enough, because the game reports power income after sharing it. Counting
    panels instead: 15.4.
  - recycling alien eggs for metal made no clear difference (10.8, high spread).
  - builders run home when aliens are close, and the first guns stand packed around the base: **20.1, never below 18**.
- **Correction:** the 20.1 came from four lucky seeds. On eight new practice seeds (1000-1007) the same version lasted 12.8 minutes on average, and
  half of those bases fell at minute 5-6. Never judge a version on four seeds.
- Cause: the first wave comes at 3:20 and only about three guns were finished; builders stood in front of them. Fewer builders and mines at first,
  two area-damage guns first, guns from minute 1, builders hide behind the base: the four worst seeds went from 5.8 to 16.7 minutes.
- Builders stay at work when three of our guns are near, and the nearest mines get their own guns: 18.2 on the same four seeds
  (14.8 on three seeds without guns at the mines). One of the four still fell at 5.7.
- `train.py` practises on seeds 1000-1007 (3 seeds first, then all 8).
- 2026-12-26, 1.8 hours of `train.py` (52 tries): 18.4 -> 20.8 minutes on seeds 1000-1007, the seeds used to choose it. More number tuning will not reach 30.
- **Why bases fall near minute 18:** the game's wave formula grows with time and with the number of living nests (about 14 by then), tougher
  aliens arrive at minute 18, and our mines (2-6) and power (11-14 panels) stop growing. The bot never attacked a nest.
- Next version (written, still being tried in practice): a small squad hunts the nests it has seen between waves and defends at home during them;
  the power target grows with time.
- 1.8 h tuned numbers on fresh seeds 1010-1017: 17.7 minutes against 16.0 before. Squad on 1010-1013: 22.2 (four games: too few).
- Seeds 1020-1027, same games for all: no squad 19.1 (0 of 8 reached 30), squad 21.3 (2 of 8), squad + builders wake up 21.0 (0 of 8). **A small gain, not
  proven.** The long games had about 20 knights at minute 22; games lost at minute 5-7 had spent their first metal on about 10 light raiders.
  Next: a later, heavier squad.
- Same seeds 1020-1027: later, heavier squad ("late") **24.5** (1 of 8 reached 30), an even bigger one ("big") 19.7. On seeds 1000-1007 the late
  squad gave only 21.4 (0 of 8), so 24.5 was partly the easier seeds. Over all 16 games: 22.9 minutes, 1 of 16 survived.
- 2026-12-26, about 1.7 more hours of `train.py` from the late squad (166 matches; stopped by the command's time limit): one accepted change,
  21.4 -> 21.9 on seeds 1000-1007 (1 of 8), within luck. Number tuning has stopped helping.
- **Paused, not passed.** The final (seeds 5001-5010) was never run. To go on, change the plan, not the numbers: metal income stays at 15-20/s
  because the base keeps 2-6 mines. Numbers: `devtools/zerok_survivor/results/` (`late-squad.json`, `practice-best.json`).
- 2026-12-27, **the plan changed: hunt the nests.** The game's own rules (its open source spawner) say: a wave grows with the number of living nests,
  and the aliens evolve faster while too few nests are killed (each wave without a kill adds more speed). Our bot had killed 0-3 nests in a whole game.
  Now packs of fast robots search the map from minute 2 and destroy nests; guns protect the base.
- Practice, seeds 1020-1027: **8 of 8 survived 30 minutes** (the best old version: 1 of 8 on the same seeds).
- Seeds 1030-1039: one base fell because an order arrived late and the bot built two factories (fixed). With that fix 5 of 8 survived (two more games
  were stopped by accident, out of memory, and do not count). The losses: builders ran away while 450 metal lay unused; an army stood still for
  17 minutes in front of nests it could not destroy. Both fixed: **8 of 10** on the same seeds.
- **Frozen 2026-12-27** before the final: `survivor.lua` sha256 edb058e9b2fa5cd2…, all files and numbers in `results/frozen.json`. `final.py run` plays seeds
  5001-5010 once, our bot and CAI.

## The final: PASS, narrowly (2026-12-27, played once, `results/final.json`)

| | Needed | Our bot | CAI |
|---|---|---|---|
| Alive after 30 minutes | 6 of 10, and more than CAI | **6 of 10** | 1 of 10 |

| Seed | Our bot, minutes | CAI, minutes |
|---|---|---|
| 5001 | **30, alive** | 12.52 |
| 5002 | **30, alive** | 17.38 |
| 5003 | **30, alive** | 21.95 |
| 5004 | **30, alive** | **30, alive** |
| 5005 | 21.73 | 25.93 |
| 5006 | 8.72 | 29.4 |
| 5007 | 21.17 | 5.95 |
| 5008 | 10.22 | 13.21 |
| 5009 | **30, alive** | 10.36 |
| 5010 | **30, alive** | 6.12 |

**Say with it, always:** it passed with nothing to spare; four bases fell (one after 8.7 minutes). On three of those four seeds CAI lasted longer. 30 minutes is not
the whole game: the queen comes after about an hour. One map, level Normal, local and offline. The bot is a program with rules and about 17 tuned
numbers, not a neural network. No broken match, nothing repeated. Seeds 5001-5010 are used up: a changed bot needs new ones.

**Evidence files added later:** `results/frozen.json`, `results/final.json` and `results/hunters.json` (the bot's numbers) were missing from the first pull request,
because `.gitignore` skips `*.json`; they were added the same day, unchanged. Committed before the final (346d192): the code and the start of the bot's sha256
(edb058e9b2fa5cd2). The code in this repository still has the sha256 values listed in `frozen.json`.
