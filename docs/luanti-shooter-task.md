# Task: win fights in a Luanti shooter, and never shoot your friends

**Written on 2026-12-26, before any training.** Status: collecting pictures.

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
