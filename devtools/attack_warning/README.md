# Attack warning: is she being attacked right now, and from where?

The owner, 2026-12-27: "design a warning detector when an enemy is attacking you; do not keep frozen while they are attacking you".

| File | Who | What |
|---|---|---|
| `judge.py` | Studio | the judgement from all signs; works with health and near bars alone |
| `bench.py` | Studio | made-up minutes: attacks from the front and from behind, and what fools a warning |
| `mobs.py` | BOT | finds the red "an enemy noticed you" mark and remembers where each mob is by compass, also behind her (2026-12-28; made-up pictures and one mark the owner cut out; **not measured in the game yet, nothing acts on it**) |
| `signs.py` | PC session | finds the red enemy mark, the status words and the red numbers in real pictures (private) |
| `survival.py`, `leave.py`, `drive_explore.py` | BOT | what is done with it |

## Two steps
1. **`keep_moving`**: health fell on two looks one after the other (or red numbers on two looks). Early and cheap: from here on she never stands. It can be wrong (a fall, another
   character); then she has only walked on.
2. **`attacked`**: surely an enemy. Hurt **and** a health bar or the enemy mark in sight; or the enemy mark pointing at a bar close by, which can come before the first hit.
   With **`unseen`**: hurt twice within 6 seconds and nobody in sight: an enemy behind her, or burning ground. Get away; do not fight.

The PC session proposed "any two signs". Two changes, because they were fooled in the made-up minutes: a fall gives lost health and red numbers together, and rain makes her wet
beside a harmless enemy. The status word is therefore only taken in, not used, until real pictures show that it helps.
A sign counts when it was there on two of the last four looks. `since` is when the attack was first sure; it ends after 3 seconds without a sign.

## Made-up minutes (never used while writing the rules: 1001-1040)
See `python devtools/attack_warning/bench.py 1001 1041`. They say nothing about Genshin; the numbers from the PC's pictures and one live run do.

| Judge | Attacks noticed | Seconds after the first hit, middle / 9 of 10 | Wrong in 100 calm minutes |
|---|---|---|---|
| today: health only | 80 of 80 | 0.2 / 0.2 | 42.5 |
| keep moving, health and bars | 80 of 80 | 0.2 / 0.2 | 46.1 |
| surely an enemy, health and bars | 40 of 80 | 0.2 / 0.2 | 0.4 |
| keep moving, and the enemy mark | 80 of 80 | -0.7 / 0.2 | 45.7 |
| surely an enemy, and the enemy mark | 80 of 80 | -0.7 / 0.2 | 0.4 |
| keep moving, all signs | 80 of 80 | -0.7 / 0.2 | 46.8 |
| surely an enemy, all signs | 80 of 80 | -0.7 / 0.2 | 0.4 |

(Less than 0: before the first hit, because the mark shows the enemy coming. Wrong for "keep moving" are falls, burning ground and a character change.)
Half of the attacks come from behind: without the enemy mark nobody can be seen there, so they are `unseen`, not "surely an enemy". That is right, not a miss.
