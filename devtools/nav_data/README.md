# A model that learns to walk from our own recordings

The owner's plan (2026-12-28): demonstrations and practice worlds, then learning by copying, then corrections, then rewards, then other games. This page says where we are and what comes next.

## Step 1: what do we already have?

```
python devtools/nav_data/stock.py .dev-data/game_sessions --videos F:/botmmo-recordings/genshin-videos --list .dev-data/nav_data/walks.jsonl
```

It sorts every second of the finished walks into the plan's kinds and prints counts only. Then we record **only what is missing**.

## What our own tests already say about the plan

| Part of the plan | What we measured | So |
|---|---|---|
| MobileNetV3 + memory (TCN) | walks once it keeps a 3 x 3 map of the picture; averaged to one number it got stuck all the time | keep it, with the 3 x 3 map |
| Depth Anything V2 Small | same edges found as with our small nets (73 % and 82 %) | not in version 1 |
| Corrections (DAgger) | three rounds did not save a walker without memory: 0 of 10, 1 of 30, 0 of 30 | memory first; stop after a round that is not better |
| Eyes from other games | worse than starting from zero, twice (`docs/genre-base-models.md`) | each game learns its own eyes |
| Seeing the wall in time | practice lands: 1.08 instead of 2.79 recoveries a run | this is the part that must be learned well |

## Version 1

One small net on top of what works, not instead of it. Picture, small map and the last 2 seconds go in. Out come: which of the 8 ways are open, and how sure it is. **The planner still decides**, so a wrong answer cannot walk her off a cliff by itself.

**The rule, before any training:** on practice lands that were never used, the walker with version 1 needs at least 25 % fewer recoveries than the walker with today's eyes, finds at least as many new squares, and one look takes at most 50 ms on the owner's PC. Then ten matched pairs in the game, only on the owner's word. Otherwise it is not used.

Rewards (reinforcement learning) only after that, in practice worlds. A bigger network only when the small one is beaten by its own test, not before.

Pictures of Genshin and models trained on them stay private and are never published.
