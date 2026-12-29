# Physics in our game AIs: shared research

**The goal:** an autonomous gaming system, a future feature of BOT-MMORPG-AI. It is research. Nothing here is a promise or a feature of the app yet.

**The idea:** calculate what is known, remember what was met, learn only what is left.

This folder is the shared memory of **all sessions** (BOT, Games, PC, AI Video Studio) and of every future one. Read it before you start, write to it when you finish.

| File | What |
|---|---|
| [LOG.md](LOG.md) | all results in one table, newest first |
| `log/` | one file for each result, successes **and** failures |
| [constants.json](constants.json) | physics numbers measured per game |

## What we know today (2026-12-29)

| Statement | How sure |
|---|---|
| Known laws save training data when places and speeds are **given** | shown in one game (football) |
| Metres + map + checker arrive more often than copying keys from the same pictures | shown in small made-up worlds, just over the limit |
| Asking a network for seconds or metres instead of yes/no makes learning cheaper **from pictures** | **not shown**: unclear on Genshin pictures, Luanti test open |
| Planning in an exact copy of the game makes a player much stronger | shown in one game; only for games we can copy |
| With perfect eyes the walker arrives; with its own eyes it falls | shown in made-up worlds. **The eyes are the main problem** |
| Physics makes our AI better in Genshin or another real online game | **not tested** |

## How to add a result
```bash
python devtools/physics/log.py new --session pc --game genshin --title "Falls from the small map"
# fill in the file, then:
python devtools/physics/log.py build
```
1. Write the question and the pass rule **before** the run (`rule_first: yes`).
2. Log failures and unclear results too. They save the next session from doing the same again.
3. **Never change or delete an old entry.** Wrong? Write a new one with `corrects: <file name>` in its header.
4. Numbers need their limits: how many runs, which worlds, real game or not.
5. One file per result, so two sessions never write to the same file. If `LOG.md` has a merge conflict, run `build` again.
6. If a result changes "What we know today", change that table too.
7. Private things stay private: no pictures or recordings of commercial games, no account data, no keys.

## Read more
- [Football study and the mathematics behind it](../autonomy-math.md)
- Walking: `docs/math-autonomous-play.md` and `docs/autonomous-model-design.md` (branch `feature/walk-with-map` until merged)
- Genshin and maps: `docs/learning-lab/math-of-autonomous-play.md` (branch `pc/plans-1229` until merged)

## Next questions
1. Do metres help eyes in Luanti? (BOT, running)
2. Time to contact on Genshin pictures again, with 3 seeds and 3 draws (PC, proposed)
3. A body test program: measure the six numbers in `constants.json` for any new game
4. Can a network learn from the football planner and then play alone? (Games session, waits for the owner)
