# History

Made by `python docs/physics/log.py build` from the files in `entries/`. Do not edit by hand. Newest first.

| Date | Who | Game | Question | Result | Evidence | Numbers |
|---|---|---|---|---|---|---|
| 2026-12-29 | Video Studio | Google Research Football | [Does trying options ahead in a copy of the game make our player stronger?](entries/2026-12-29-studio-planning-with-saved-game.md) | ✅ helped | practice | 70:0 goals against 18:3 in the same 8 matches (better in 8 of 8, p = 0.004) |
| 2026-12-29 | Video Studio | all games | [Can one AI play every game by itself?](entries/2026-12-29-studio-is-it-solvable.md) | 📐 found out | calculated | every game perfectly: no; one family of games with memory, checks and retries: practically yes |
| 2026-12-29 | Video Studio | Google Research Football | [Do the same keys from the same saved moment give the same result, and how fast does a small mistake grow?](entries/2026-12-29-studio-football-repeatable.md) | 📐 found out | practice | 65 of 65 the same; a half-second mistake: 0.4 m off after 1 s, 6.2 m after 5 s (median) |
| 2026-12-29 | Video Studio | Google Research Football | [Does a built-in law of motion need fewer examples?](entries/2026-12-29-studio-ball-law.md) | ✅ helped | practice | law + learned rest with 50 examples: 4.1 m off; learning everything with 3,000: 4.8 m |
| 2026-12-29 | PC training | Genshin Impact, recordings only | [Does "seconds until contact" need fewer pictures than yes or no?](entries/2026-12-29-pc-time-to-contact.md) | ❔ not clear | real game, offline | AUC with 10, 50 and 100 % of the runs: 0.844, 0.846, 0.899 against 0.893, 0.794, 0.935 for yes or no |
| 2026-12-29 | PC training | Genshin Impact, recordings only | [Does its knowledge pass over to Genshin pictures?](entries/2026-12-29-pc-large-minecraft-network.md) | ✅ helped | real game, offline | AUC 0.931 against 0.853 for the same network untrained; our eyes in use: 0.968 |
| 2026-12-29 | PC training | Genshin Impact, recordings only | [Can we see a wall coming only from how the picture grows, without learning?](entries/2026-12-29-pc-growing-picture.md) | ❌ did not help | real game, offline | found 7 %, false alarms 7.7 %, AUC 0.415 |
| 2026-12-29 | Core AI | Luanti | [Which causes stop her on the way to the marker?](entries/2026-12-29-core-why-the-walker-fails.md) | 📐 found out | practice | 60 runs: 35 % arrive, 43 % have a fall; for 80 % about 4 of 5 of the failures must go |
| 2026-12-29 | Core AI | made-up worlds | [From the same pictures: does a player with built-in physics arrive more often?](entries/2026-12-29-core-physics-against-copying.md) | ✅ helped | made-up world | 43 against 19 of 120 with 1,000 pictures; physics without map and checker: 28 |
| 2026-12-29 | Core AI | Luanti | [Do recordings of people in another game make the eyes better?](entries/2026-12-29-core-minecraft-recordings.md) | ❌ did not help | final test | AUC 0.889 with and without; five times more own lessons: 0.922 |
| 2026-12-29 | Core AI | Luanti | [Do eyes that learn metres need fewer pictures?](entries/2026-12-29-core-metres-or-closed.md) | ⏳ still running | practice | no numbers yet |
| 2026-12-29 | Core AI | made-up worlds | [Is "how sure" on the map better than plain yes or no?](entries/2026-12-29-core-how-sure-are-the-eyes.md) | ✅ helped | made-up world | 111 of 160 arrive instead of 57; no eyes at all: 51 |
