# Foes: one entrance to every way of finding enemies

Asked for by the owner on 2026-12-28: "design a tool such we can reuse the technology used before and integrate in Genshin Impact". We had eleven ways in seven games, each with its own
form. Here they give one answer: **who is where, friend or enemy, how sure, and who saw it.** Nothing is copied: each way stays in its folder. No keys, no game memory; it only reads pictures.

```
picture ─┬─ bar      red bar over an enemy            enemy_eyes/healthbar.py
         ├─ mark     the game's mark, also behind her attack_warning/mobs.py          ┐ Group: joins them,        near()    enemies
         ├─ body     the whole monster (network)      enemy_eyes/eyes.py              ├ remembers by compass, ──► friends() never shoot
         └─ people   friend or enemy (network)        luanti_shooter/eyes.py          ┘ also behind her           alarm     being attacked
health ───────────── attack warning                   attack_warning/judge.py
```

| File | What |
|---|---|
| `foes.py` | `Foes(game)`: `look`, `near`, `friends`, `enemies`, `alarm`; `list` and `look` on the command line |
| `games/*.json` | one file per game: which ways, their settings, how wide the view is. **A new game is a new file** |
| `bench.py` | made-up minutes: does joining help? |
| `teach.py` | the bar finder proposes monsters, a person says yes or no, the network learns: then also monsters without a bar are seen |

## Two rules built in
1. **A way counts only after its own check on that game's pictures** (`passed` file). Without it, it is a hint: visible with `near(t, hints=True)`, never acted on.
2. **One look is not believed.** In the picture: two looks within a second, or two ways. A mark on the ground alone: four looks and a second, because fire looks like it.

A way that breaks or has no weights is reported and left out; the others go on.

## State per game
| | Bar | Mark | Body | People |
|---|---|---|---|---|
| Genshin | in use there already (17 of 19 real bars) | 28 real and 11 false in the first 40 finds; ring being measured | no weights yet: `teach.py` | - |
| Luanti shooter | - | - | - | through this tool, 750 check pictures: **87 % of 853 people found, side right for 94 %**, 49 of 990 answers where nobody was, 24 ms. These pictures were used to choose the network, so it is no test |

## Rule for `bench.py`, written before minutes 1001-1100 were run
Bar and mark together (what Genshin can have now): enemies known at least 75 % of the time, at least 25 points more than with the bar alone; a wrong one known for at most 6 seconds a minute.
How often each way misses and errs comes from real finds where we have them (bar, mark), for the network from Xonotic (68 %). **Everything else is made up**: how enemies walk, when a bar shows, how long false
marks stay. So it tests how they are joined, not how well she sees in Genshin. Practice, minutes 1-40: 90 % against 24 %, wrong 2.9 s a minute.

**Result, once: passed** ([numbers](../../docs/foes-results/test-1.json)): known 90 % of the time against 24 % with the bar alone, a wrong one 2.4 s a minute; with a network as well 94 % and 2.8 s.

## Into the explorer (BOT wires it in, the PC checks it)
1. **Watch only.** `foes = Foes("genshin")` at the start, `foes.look(now, full, cam, health)` where `healthbar.find(full)` is called today, and write `near(t, hints=True)` with `by` and `way` to the log. Nothing acts on it.
2. The PC looks at 50 of the logged marks and, if at most 1 in 20 is wrong, writes `.dev-data/enemy_eyes/marks_checked.json` with `{"pass": true, "seen": 50, "wrong": n}`.
3. Then `enemies(t, cam)` can feed `survival.Seen` (level and kind still from `levels.py`). First use: turn towards an enemy behind her or walk away from it. Then three pairs of runs, with and without.

## Teaching the network (PC, pictures stay there)
```
python devtools/foes/teach.py propose --pictures <folder with runs> --out .dev-data/enemy_eyes/teach1
python devtools/foes/teach.py sheet --out .dev-data/enemy_eyes/teach1        # look at ten first: does the box hold the monster? if not, change DOWN, WIDE, HIGH
python devtools/foes/teach.py keep --out .dev-data/enemy_eyes/teach1 --yes 1-20 --no 21,22 --hidden 23
python devtools/foes/teach.py write --out .dev-data/enemy_eyes/teach1
python devtools/enemy_eyes/eyes.py train --data .dev-data/enemy_eyes/teach1 --out .dev-data/enemy_eyes/model --device cuda
```
At least 8 places and 300 looked-at pictures, half of them without a monster. Then `eyes.py check` once on new places (80 % found, at most 1 false alarm a minute). A network that only learned from
monsters with a bar may look at the bar and not at the monster: the check must also hold pictures of monsters **without** one.
