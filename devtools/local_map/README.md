# A local map with a planner: tried, no gain

Asked for by the owner on 2026-12-28. `local_map.py` keeps for every spot of 3 map pixels round her: walked, open, unknown, perhaps closed (way eyes), closed (met), water; plans the cheapest way to her target through it, keeps her way
while it is nearly as good (no swinging), and never cuts a corner. Offline only, connected through `rocky/climb_land.py` ("plan"), nothing in `drive_explore.py`.

24 new practice lands with climbing (1535-1558), 90 s a run, eyes 80 % found and 10 % false; difference to today with its 95 % range (`docs/rocky-results/local-map-practice.jsonl`, `stall-by-place-practice.jsonl`):

| | recoveries a run | new squares a run |
|---|---|---|
| A today | 2.79 | 21.3 |
| **B the climbing repair (way eyes, in `ultimate`, off)** | **1.08** (-2.71 to -0.88) | **25.4** (+1.6 to +6.5) |
| stall counts at its place only (BOT's #486 for drawn routes) | 3.08 (-0.58 to +1.29) | 19.9 |
| C local map, no eyes | 3.42 (-0.25 to +1.50) | 18.5 |
| E local map + eyes | 1.08 (-2.42 to -1.04) | 23.6 (-0.7 to +5.3) |
| stall at its place + eyes | 1.12 | 24.6 |

**What it says:** what is missing is not a cleverer plan but knowing about the wall before touching it. With the eyes, the simple rules do as well as the planner; without them, a planner only knows walls she has already met.
No final test was started for any of the new candidates. The planner stays here as an experiment: it may be worth another look for ways to a far, chosen place, or where the eyes see further than 4 seconds.
**Not measured:** D, free space from estimated depth (Depth Anything V2 Small). That model was tried for cliff edges before and brought hardly anything (`edge_eyes/README.md`); it would only be worth it if `incidents.py` says "missed" is the main cause.
The causes (`known_place` and others) before and after were not counted for these candidates.
**Corrected 2026-12-28 after a review:** the first step could cut a corner of water; now it never does (or the planner says nothing). The same 24 lands again: the same averages.
