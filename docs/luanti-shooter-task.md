# Task: win fights in a Luanti shooter, and never shoot your friends

**Written on 2026-12-26, before any training.** Status: **final test done, NOT passed** (11 of 20 games, 14 needed).

**Game:** [Block Assault (CS:MT)](https://content.luanti.org/packages/KareaGhandTrail/block_assault/) for
[Luanti](https://www.luanti.org), both free and open source (game LGPL-2.1, guns CC BY-SA 4.0). Not bundled. We play on our own
computer against the game's own soldiers, never on a public server.

**The question:** can an AI that sees only the game picture find enemies, aim, shoot them down, and spare its teammates? Both
teams wear the same clothes. Only the sleeves differ: blue is a friend, red is an enemy. Shots at friends really hurt them.

## The test
- Mode "Hunt 'N' Kill", Blue team. AI and three computer soldiers in blue against three computer soldiers in red. The game's normal
  pistol, health (20) and rules. Rounds repeat; who is down waits for the next round.
- One test game: 120 seconds. The AI gets the picture (640 x 360) and uses real keys and a real mouse. Nothing else.
- **Final test, once:** 20 games on two maps that were never used for training or tuning: Medieval Town (seeds 9001-9010) and Invaded
  Village (seeds 9011-9020). Training and practice use only Little Town, Village, A town and Savage Biomes.
- The same 20 games for two simple players: **colour-blind** (the same AI, but everybody is an enemy) and **random** (walks, turns, shoots).

## Pass rule
PASS only if all three are true:
1. The AI shoots down at least one enemy in **14 or more of the 20 games**.
2. At least **90 of 100** of its hits on soldiers are on enemies.
3. It shoots down more enemies in total than the random player, and a smaller share of its hits are on friends than for colour-blind.

"Shoots down" means the AI's own shot takes the last health. Wins of the Blue team are reported but don't count: teammates win rounds too.

## Honest limits, known from the start
- The seeing is learned. Walking and shooting follow a short rule written by a person: a **hybrid**.
- Labels for training come from the game (free and exact). In a test the AI gets the picture only.
- Rounds start after 6 seconds here, not 20, to save time. Two load-order lines and one missing number in the game were fixed so that it
  runs on the newest Luanti (`setup.sh`).
- A few still pictures of Medieval Town were looked at while testing the labels. No picture of it was used for training or tuning.
- During play the chat, the names over the heads and leftover spectator text are hidden, so the AI cannot read who is who. It has to
  look at the sleeves. This makes the task harder, not easier.
- Practice games were filmed by the helper mod's log (positions, hits) to find mistakes. The AI never gets that log.

## Frozen before the final (2026-12-26)
Last practice, 12 new games on the practice maps (seeds 401-412): an enemy down in 12 of 12, 37 enemies down, 40 of 40 hits on enemies.

| File | sha256 (first 16) |
|---|---|
| `eyes.py` | `0139ca7161070b19` |
| `game.py` | `294f3cd83dbb9e5e` |
| `nav.py` | `5ed23ba1825e194d` |
| `play.py` | `55a5866b36274bfe` |
| `player.py` | `da2418e132301a41` |
| `steps.py` | `6a47a608b77ec4b7` |
| `init.lua` | `e7e071b61c0c161c` |
| `eyes.pt` | `202a992e0c7a03bc` |
| `badge.pt` | `786b755fbcd72412` |

Final: `batch.sh 2` (two games side by side), 120 seconds each, all three players on the same 20 seeds. It runs once.

## Final result (2026-12-26): not passed
| Player | Games with an enemy down | Enemies down | Friends down | Hits on enemies / friends |
|---|---|---|---|---|
| Our AI | 11 of 20 | 22 | 0 | 22 / 0 |
| Colour-blind twin (everybody is an enemy) | 14 of 20 | 32 | 118 | 45 / 137 |
| Random keys | 0 of 20 | 0 | 19 | 37 / 69 |

1. An enemy down in 14 or more games: **no** (11). Invaded Village 7 of 10, Medieval Town 4 of 10.
2. 90 of 100 hits on enemies: **yes** (22 of 22).
3. More enemies than random (22 to 0) and a smaller share of friend hits than colour-blind (0% to 75%): **yes**.

**What went wrong:** in most lost games the AI arrived late or never. In Medieval Town an enemy was within 30 blocks for only 0 to 40% of
the time: the way there is long and winding, its team is faster, and the round is over before it gets to the fight. Seeing and sparing
friends worked on both new maps. The next version must find the way better; it needs a new test on maps not used so far.

The computer was restarted while the random player was playing. The 40 finished games of the other two were already saved; random had no
finished game and was started again from its first seed.

## Filming (after the test)
The films for the video are new games with the same frozen eyes and rule, on seeds 9111 and up, not the test games. This computer has no
graphics card, so the whole world runs at a quarter of its speed while filming in Full HD, and the film plays back at normal speed
(`play.py --speed 0.25`, the `arena_speed` part of `arena/init.lua`): soldiers, bullets, falling and animations slow down together, and
the soldiers get as many decisions per second of the game as normal. Two lines changed for that after the final, both without effect at
normal speed: the wait between two decisions in `play.py`, and the turning speed in `player.py` count in game time.

`film_queue.sh OUT < list` films a list of games, `film_hd.sh` films one and checks that every picture is new, `pair.py` makes the staged
picture of a friend next to an enemy. The video itself is made in AI Video Studio (`docs/VIDEO_RECIPES.md`, "Luanti shooter").
