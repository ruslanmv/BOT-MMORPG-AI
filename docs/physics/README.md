# Physics in our players: shared research

**Goal:** an autonomous player for BOT-MMORPG-AI that plays by itself and learns every new game faster. It is a **future feature** and still research;
the app does not have it yet. This folder is the common memory of all sessions: what was tried, what helped, and what did not.

**The idea in one line:** calculate what is known, remember what was met, learn only what is left.

- [HISTORY.md](HISTORY.md): every result in one short line. **Start here.**
- `entries/`: one small file for each result.
- `constants.json`: numbers measured per game, such as walking speed. Say how each number was measured.

## What we know so far (2026-12-29)
| | How sure |
|---|---|
| Built-in laws save examples when places and speeds are **known** (football) | fairly sure |
| Physics together with a map and a safety check beats copying keys in made-up worlds | passed, just at the limit |
| The eyes are the weak point: with perfect eyes our walker arrives almost always | fairly sure, made-up worlds |
| Asking the eyes for metres or seconds makes them learn from fewer pictures | **no**: no gain in Luanti (48 exam worlds), unclear on Genshin pictures |
| One pair of eyes can serve two experts (walls, edges) in half the time | passed in Luanti practice; adding an expert later: not passed |
| Planning ahead in a saved copy of the game makes a player much stronger | sure for one game and one level; slow: about 14 minutes of one core for a 5 minute match |
| It works in a real, large game | **not shown** |

## For every new game
1. **Possible?** Is there a safe way, in time?
2. **Measure** speed, turning, highest step, jump and falls. Take the median and throw out impossible values.
3. **Perfect eyes first:** does everything else work when the eyes are always right?
4. **Then its own eyes.**
5. **Compare** with the same player without physics, from the same pictures. Physics stays only if it wins.

## Add a result (all sessions)
```
python docs/physics/log.py new --who core --topic "short name"    # core, pc, games, studio, chatgpt, owner
python docs/physics/log.py check
```
Fill in the file and put it into your own pull request. Core AI rebuilds `HISTORY.md`, so two sessions never change the same file.

- **Keep it short:** one line for the table (at most 110 characters), a few lines in the file. No raw rows, logs or pictures: at most 2 KB for each result (a test checks it).
- Add **failures too**, with the same care.
- Say how strong the evidence is: calculated; made-up world; practice; final test; real game, offline; real game, live.
- Say honestly if the rule was written **before** the run.
- Never change an old result. A correction is a new file with the line `- **Corrects:** name-of-the-old-file.md`.
- Numbers only for commercial games: no pictures, recordings, models or player names.
- Text without results (plans, ideas) does not belong here; the plan is in [PROGRESS.md](../PROGRESS.md).

## Next questions
1. Do eyes that also learn the height of the ground see edges better? (running)
2. Does she arrive more often in Luanti with her own eyes, map and checker?
3. Which part gives most: map, checker or metres?
4. The body test as one program for any game, first in Luanti, then in Veloren.
5. Do the same parts work in Veloren with only new numbers and new eyes?
