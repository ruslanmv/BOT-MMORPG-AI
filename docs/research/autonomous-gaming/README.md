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
One line per experiment or finding, essentials only:
```
- YYYY-MM-DD · <session> · <what> → <key numbers> → <conclusion> (<link to the code or document>)
```
Keep the repository small: no long texts, no copies of results, no pictures or weights. Details live where they already are (the linked
document, the commit, the pull request). LOG.md stays under about 100 lines: when it gets longer, fold the oldest lines into a sentence in
SUMMARY.md ("History by month") and delete them. Update SUMMARY.md whenever a conclusion changes.

Rules: numbers only; the rule written down before the test; failures recorded as carefully as successes; every claim linked to its
code. Genshin material stays private; only its numbers appear here.
