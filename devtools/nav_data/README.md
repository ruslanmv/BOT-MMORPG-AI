# A model that learns to walk from our own recordings

The owner's plan (2026-12-28): demonstrations and practice worlds, then learning by copying, then corrections, then rewards, then other games. This page says where we are and what comes next.

## Step 1: what do we already have?

```
python devtools/nav_data/stock.py .dev-data/game_sessions --videos F:/botmmo-recordings/genshin-videos --list .dev-data/nav_data/walks.jsonl
```

It sorts every second of the finished walks into the plan's kinds and prints counts only. Then we record **only what is missing**.

## Step 2: the experience recorder

`experience.py` writes down what she saw, what the engine decided and, with hindsight, what came of it: `good`, `bad` or `unclear`. After a bad decision it looks for the way that worked right after and keeps it as the correction. So the engine teaches, but its mistakes are not copied.

- In the game: `drive_explore.py ... --experience` (off unless asked for; pictures stay in the private run folder on the PC).
- In practice lands: `python devtools/nav_data/practice_record.py 1801 1901 .dev-data/nav_data/practice`.
- It only watches: four lands walked with and without it gave exactly the same steps.

**Found on the first try (2026-12-28): the practice lands cannot teach her to see walls.** Their camera picture is flat green, the slopes are not drawn. They are good for the small map and for planning. For seeing, we need a world with real 3D pictures and known truth: Luanti (`outdoor_obstacles/luanti_walk.py`), then the PC's own recordings.

**Is the engine too slow?** Not now. In practice lands it needs about 50 ms a look here, with the picture making counted in, and looks once every 350 ms. The biggest part is following paths on the small map. The way eyes add 67 ms on the PC. A student that is 9 times faster would therefore not make her walk faster. **Seeing better comes first, speed second.** Speed starts to matter with several eyes together (limit: 50 ms for all, see `docs/feature-datasets.md`).

## What our own tests already say about the plan

| Part of the plan | What we measured | So |
|---|---|---|
| MobileNetV3 + memory (TCN) | walks once it keeps a 3 x 3 map of the picture; averaged to one number it got stuck all the time | keep it, with the 3 x 3 map |
| Depth Anything V2 Small | same edges found as with our small nets (73 % and 82 %) | not in version 1 |
| Corrections (DAgger) | three rounds did not save a walker without memory: 0 of 10, 1 of 30, 0 of 30 | memory first; stop after a round that is not better |
| Eyes from other games | worse than starting from zero, twice (`docs/genre-base-models.md`) | each game learns its own eyes |
| Seeing the wall in time | practice lands with **made-up** eyes (right on 80 % of the walls, wrong on 10 % of the open ways): 1.08 instead of 2.79 recoveries a run | this is the part that must be learned well |

## Version 1

One small net on top of what works, not instead of it. Picture, small map and the last 2 seconds go in. Out come: which of the 8 ways are open, and how sure it is. **The planner still decides**, so a wrong answer cannot walk her off a cliff by itself.

**The rule, before any training:** on practice lands that were never used, the walker with version 1 needs at least 25 % fewer recoveries than the walker with today's eyes, finds at least as many new squares, and one look takes at most 50 ms on the owner's PC. Then ten matched pairs in the game, only on the owner's word. Otherwise it is not used.

**Which practice lands** (`rocky/climb_land.py`): 1801-1900 for training and choosing, **1901-2000 for the one test**. Used up or set aside, never for version 1: 902-1000, 1101-1160, 1201-1256, 1301-1558, 1601-1800.

**Two traps, written down before training (2026-12-28):**
- "Today's eyes" in these lands are made up, not the real network. Beating them says that version 1 is better than eyes of that quality, not better than the real ones. So version 1 must also be at least as good as the real eyes on the same marked game pictures (at least 40 of 50 closed and 40 of 50 open), and only the matched pairs in the game decide.
- Version 1 must not learn how the practice land is drawn. It is trained and tested with other colours and textures too, and its result on game pictures counts more than the one in the lands.

**Cliffs:** no real fall is known, because the night videos have not been searched yet (`devtools/falls`). That is "not looked", not "none".

Rewards (reinforcement learning) only after that, in practice worlds. A bigger network only when the small one is beaten by its own test, not before.

Pictures of Genshin and models trained on them stay private and are never published.
