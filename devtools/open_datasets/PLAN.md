# Learning from free recordings: the plan (2026-12-29, written before any training)

The owner: use open data to improve our technology in our own sandbox. **Goal: the walker learns faster in a new game, shown with
numbers.** Costs nothing, runs on the CPU here, publishes nothing.

## The idea
1. **School:** from people's recordings the eyes learn what matters for walking: where do people turn next, when do they jump?
2. **Practice:** she walks alone in Luanti; the walk itself labels the pictures, open or closed. No person needed.
3. **Exam:** old and new version in the same unseen worlds. Only a better one is kept.
4. Back to 2, with the moments in which she got stuck.

## Data
| Source | Use | Licence |
|---|---|---|
| MineRL BASALT "find a cave": people walk in open country; 5,466 recordings, 23 players, 61 sessions | step A, about 5 GB fetched, about 0.3 GB kept | the project is MIT; the pictures show Minecraft, so its own guidelines count too |
| OpenAI's other Minecraft recordings | later, more of the same | code MIT; no own licence for the videos found |
| Open P2P, 40+ games, 20 TB | later, on the PC, one game at a time; needs a search through 545 packages | game pictures belong to the game makers; GTA stays private |

`basalt.py` keeps two small pictures a second with the keys and deletes each video at once. Data stays in `.dev-data`, never in Git.

## Step A: does the school help the eyes? (the first experiment)
- **Two students, equal in everything else:** *plain* starts from the usual ImageNet network; *schooled* starts from the same
  network after it learned from the Minecraft pictures (turn left / straight / right in the next second, jump or not).
- **Both then learn from the same Luanti lessons** seen from behind, twice: with **20 worlds** (21001-21020) and with
  **100 worlds** (21001-21100). Choosing worlds 21101-21120. Three starts each (seeds 0, 1, 2): 12 trainings.
- **Exam worlds: 21121-21160**, looked at once, after all trainings are finished.
- **Measure:** how well closed ways are told from open ones (AUC, mean of the three starts), and closed ways found at the
  limit from the choosing worlds.

**Passed:** with 20 worlds the schooled student is better by at least 0.02 AUC, the difference stays above zero in at least 95 % of
2,000 draws of whole worlds, and with 100 worlds it is not worse by more than 0.005.
**Failed:** otherwise. Then the school is not used, and it is written down here. **Cannot be said:** fewer than 60 closed pictures in the exam.

## What follows
| | Only if | What |
|---|---|---|
| B | A passed | the schooled eyes in the marker walk with the own map ([rule](../../docs/open-world-m1-task.md)) |
| C | the key guesser is right on players it never saw, clearly better than "always forward" | it labels recordings without keys, for example our 42 Genshin runs, on the PC, private |
| D | B walks better | practise, train, exam, keep the better one, as one program without a person (M6) |
| E | A passed | the same exam in Veloren: does the school also help in a second game (M4)? |
| F | A passed | the same school with **Open P2P** ([dataset](https://huggingface.co/datasets/elefantai/p2p-full-data)), on the PC: 20 to 50 hours of games seen from behind the character, then this exam again with new worlds |

**Step F, already found out:** one sample was read and converted (2,456 pictures, keys and mouse complete). `annotation.proto`: message 3 per
frame; in it 1 = the player: 2.1 keys, 4.1 mouse place, 4.3 mouse movement (x, y), 4.9 mouse buttons. The list of games does not say in which of
the 545 packages (4 to 32 GB) a recording is, so packages are read as a stream, only walking games are kept, and it stops when there is
enough. GTA V (about 319 h) and San Andreas (115 h) contain much driving: sort by what is seen. Everything trained on them stays private.

What this cannot give: a map, a goal, the way off a rock (good players rarely get stuck), Genshin's own cliffs.

## Result of step A (2026-12-29): failed
Exam once, 40 worlds, 3,009 pictures, 723 of them closed (`step-a-exam.json`).

| Lessons | Without the school (AUC) | With the school | Gain |
|---|---|---|---|
| 20 worlds | 0.8890 | 0.8890 | 0.0001 (above zero in 52 % of the draws) |
| 100 worlds | 0.9216 | 0.9258 | 0.0043 |

A school on people's Minecraft recordings made the eyes no better. Five times more lessons of our own did (0.889 to 0.922). So steps B, E and F are not
done in this form. The comparison starts from a network that already knows everyday pictures; the PC's test of the much larger VPT network against
the *same network untrained* (+0.078) answers another question and does not contradict this.

## Sharing later
Two versions stay apart: trained only with our Luanti walks, and with the school. If the first is just as good, only that one is
offered for publishing. Model cards name every source. Nothing is published before its test and the owner's word.
