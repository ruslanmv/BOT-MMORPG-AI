# Teeworlds: can an AI win a duel on a map it has never seen?

Two round fighters, one map, six weapons and a grappling hook. Teeworlds 0.7.5 is free and open source
(zlib licence, pictures CC-BY-SA 3.0): [teeworlds.com](https://www.teeworlds.com). All matches here are local, never on public servers.

**This is also a test of working together.** Claude Code builds and measures; ChatGPT/Codex gives the maths and reviews the
plan through the private mailbox. Start of the work: 2027-01-02 10:15 UTC. Hours and number of questions are written down below.

## The rule (written before any practice)

- **The player** is one neural network. It gets what a player can know: itself, the map around it, pickups near it and the
  opponent only when nothing solid is in between. No look-ahead and no script help when it plays.
- **The opponent** is one fixed scripted fighter. It counts only after it beats a fighter with random moves in at least
  23 of 24 practice matches. Then it is frozen by its sha256, before the network is trained for the check.
- **A match** ends at 10 points or after 5 minutes of game time. The one with more points wins; a tie is not a win.
  Falling into spikes costs a point, as in the game.
- **Maps** are split by sha256 of `teeworlds-duel-2027:<map>`, not by taste:
  - practice: dm2, dm6, ctf6, ctf2, ctf8, ctf7, dm8, ctf1 (flags are ignored)
  - check, for choosing between versions: dm7, dm1, ctf3, dm3
  - **final, never opened before the final test: lms1, dm9, ctf5, ctf4**
- **Final test, once, after the network is frozen by its sha256:** 24 matches, 6 on each final map, with seeds 9001 to 9024,
  sides swapped every second match. **Passed** when the player wins at least 15 of 24 **and** at least 12 more than
  the same network with random weights. Otherwise it failed and is written down as failed.

## Log

| When (UTC) | What | Result |
|---|---|---|
| 2027-01-02 10:16 | Game starts here, two players on dm1, 8 MB | works, no graphics card needed |
| 2027-01-02 before 10:24 | Arena: the game's own server code as a library (`devtools/teeworlds/`) | about 600 times faster than real time |
| 2027-01-02 before 10:24 | Scripted fighter against a random mover, practice maps | first version 21 of 24 (fell into pits on ctf6), then 72 of 72 |
| 2027-01-02 10:27 | Scripted fighter frozen | fingerprint in `tests/test_teeworlds_duel.py` |
| 2027-01-02 10:25 | First lesson: the network copies the scripted fighter, one decision every 0.08 s | running |
| 2027-01-02 11:27 | 50 minutes of practice on the eight practice maps | 17 of 48 on those maps, **0 of 48** on the check maps: it learned the maps by heart |
| 2027-01-02 11:31 | 600 made-up arenas (`devtools/teeworlds/maps.py`): half pieces of the practice maps, half invented. 560 to practise, 24 kept unseen | the same network wins 1 of 48 on the unseen ones |
| 2027-01-02 11:32 | 60 minutes of practice on them, also seen in a mirror | unseen made-up arenas 1 -> 6 of 48, check maps 0 -> **3 of 48**, practice maps 17 of 48. 2.7 points for and 3.7 against a minute, still rising |
| 2027-01-02 12:34 | The player now also gets a small map around it (31 x 19 tiles: wall, spikes, no hook), the same a person sees on the screen. 60 more minutes | **no help**: unseen made-up arenas 4 of 48, check maps **1 of 48**, practice maps 12 of 48. Still about 2.4 points for and 3.6 against a minute. The version before stays the best |
| 2027-01-02 13:36 | Before more practice: why does it lose? One part after the other is swapped with the scripted fighter's choice (`devtools/teeworlds/why.py`, only for measuring, 48 matches each) | **Too slow:** the scripted fighter itself wins 17 of 48 with a decision every 0.08 s, but 29 of 48 every 0.04 s. Shooting and moving both cost about 2 points a match: our moves with its shots 5.9 to 8.1, its moves with our shots 6.1 to 9.6, all ours 5.0 to 8.5 |
| 2027-01-02 13:45 | 60 minutes of practice with a decision every 0.04 s, from the best version, without the small map | **stopped after 26 minutes:** the reward for trying new things, now given twice as often, made the aim shake seven times more (0.05 -> 0.35). It scored 1.6 points a minute instead of 2.4 |
| 2027-01-02 14:08 | The same again, but the aim may shake only a little (0.08) and trying new things is rewarded less | **stopped after 6 minutes:** 2.1 -> 1.7 points a minute. The first steps were far too big (0.08 instead of 0.03), so it forgot what it knew |
| 2027-01-02 14:13 | First only the judge of the situation learns (12 rounds), then steps three times smaller, twice as many moments for each step. 5 minutes | steady at 2.5 points for and 3.2 against a minute (the version before: 2.6 and 3.7) |
| 2027-01-02 14:19 | The same for 60 minutes | **no help**: unseen made-up arenas 5 of 48, check maps 2 of 48, practice maps 13 of 48. 2.5 points for and 3.3 against, flat for the whole hour. More practice of this kind does not help |
| 2027-01-02 16:10 | Back to the lessons, done properly: the first ones were on the practice maps only and the copy won 2 of 48. Now 560 made-up arenas, also in a mirror, a decision every 0.04 s, the small map from the start, a network twice as wide. Ready-made routes and aim angles from the script were considered and **not** used: the rule says no script help | 40 minutes: it picks the teacher's move in 75 to 80 of 100 moments and its aim is off by 6 degrees (about 2 of them are the teacher's own shake). **Copying alone is not enough:** unseen made-up arenas 0 of 48, practice maps 1 of 48, check maps 1 of 48, about 4 points to 9. The teacher knows the whole map and where the hidden opponent is; the pupil does not |
| 2027-01-02 16:55 | Does it lose because it always takes its favourite move and gets stuck? Played with varied moves, as in practice | no: 0 of 48 on made-up arenas and 0 of 48 on practice maps |
| 2027-01-02 17:03 | The best version so far (from 12:31), not trained further, only deciding every 0.04 s instead of 0.08 s. Two ways to play: varied moves / always the favourite | **better:** practice maps 31 / 23 of 48 (before 17), unseen made-up arenas 8 / 11 (before 6), check maps **7 / 0** (before 3). So the hour of practice from 14:19 had made it worse (13, 5 and 2) |
| 2027-01-02 17:01 | 60 minutes of practice, starting from these lessons, with the small map | running |
