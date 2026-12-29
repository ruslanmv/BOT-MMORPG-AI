# Research: an autonomous gaming system (a future feature of BOT-MMORPG-AI)

The goal: an AI that plays open-world games by itself — walks, explores, stays alive, does simple tasks — and learns each new game
faster than the last. This folder is the shared research record of ALL sessions (BOT / command center, PC training, Video Studio,
games session, and outside reviewers such as ChatGPT). It is history, not a to-do list: what was tried, how it was measured, what it
showed, and what was concluded, so nobody repeats a failed experiment or forgets a working one.

## Layout
| Folder / file | What goes there |
|---|---|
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
Rules: numbers only (no game pictures, no weights, no private paths beyond `.dev-data`), the rule written down before the test, the
failures recorded as carefully as the successes, and every claim linked to the code that produced it. Genshin material stays private;
only its numbers appear here.
