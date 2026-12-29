# Research: an autonomous gaming system (a future feature of BOT-MMORPG-AI)

The goal: an AI that plays open-world games by itself — walks, explores, stays alive, does simple tasks — and learns each new game
faster than the last. This folder is the shared research record of ALL sessions (BOT / command center, PC training, Video Studio,
games session, and outside reviewers such as ChatGPT). It is history, not a to-do list: what was tried, how it was measured, what it
showed, and what was concluded, so nobody repeats a failed experiment or forgets a working one.

## Layout
| Folder / file | What goes there |
|---|---|
| `SUMMARY.md` | READ THIS FIRST: the current state of knowledge on one page (what works, what failed, what is open) |
| `LOG.md` | the running history, newest at the bottom, one entry per experiment or finding (append only, never rewrite) |
| `math/` | the problem written down mathematically: what is solvable, which structure makes it so |
| `physics/` | physics used as structure: determinism, motion, gravity, energy, time to contact, symmetry |
| `learning/` | learned models: datasets, students, pre-training, transfer between games |

## How to add an entry to LOG.md
```
### YYYY-MM-DD · <session> · <short title>
- Hypothesis: what we expected and why
- Method: data, split, rule fixed before testing, code (path + branch/commit)
- Result: the numbers (with what they are compared to)
- Conclusion: confirmed / not confirmed / inconclusive, and what follows
```
Keep it short: an entry has at most about 6 lines; details belong in a linked document, not in the log. When LOG.md grows past
about 300 lines, the oldest month is condensed into a few lines in SUMMARY.md ("history by month") and its full text moves to
`archive/LOG-YYYY-MM.md` unchanged, so nothing is lost and the log stays quick to read. Update SUMMARY.md whenever a conclusion changes.

Rules: numbers only (no game pictures, no weights, no private paths beyond `.dev-data`), the rule written down before the test, the
failures recorded as carefully as the successes, and every claim linked to the code that produced it. Genshin material stays private;
only its numbers appear here.
