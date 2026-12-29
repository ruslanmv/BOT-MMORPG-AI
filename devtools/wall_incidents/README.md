# Wall incidents: why did she end up on a rock?

Asked for by the owner on 2026-12-28: find the causes before anything new is trained. `incidents.py` runs on the PC on finished runs, prints counts only and draws a Pareto chart.

```
python devtools/wall_incidents/incidents.py .dev-data/game_sessions/explore-12282* --videos F:/botmmo-recordings/genshin-videos --calibration .dev-data/game_sessions/calibration.json --weights <way_eyes.pt> --chart .dev-data/causes.png
```

The causes and their limits are in the head of the script. The recording is laid over the notes by the way the camera looks (small map in the video against `steps.jsonl`); a run where that is not clear is left out.

## The "48 wall encounters in 3 runs" of 2026-12-28 evening
They are 21 + 18 + 9 = the `climbs_left` of the **hunts** after runs 1, 2 and 3 (messages 20:05, 20:17, 20:28 UTC), all with a chest marker in sight. The hunt runs straight at a marker or a mark; it has no map and
does not know the way eyes. BOT's #485 ends that after the second wall. **The explorer itself had 8 recoveries in those three runs** (4, 3, 1 in 4.5 minutes: 1.8 a minute, as in the night before), and found 6, 0 and 1 new squares.
So two different faults: the hunts (paused now), and the explorer. This tool is for the explorer.
The evening's explorer runs are few: use all runs with a recording since the explorer turns its camera forward.

## What the PC found (2026-12-28, 22:32 UTC; 173 runs, 28 with a recording, 480 recoveries)
| cause | |
|---|---|
| less than 8 s after the last rock | 188 |
| all three ways called closed | 48 |
| a place she knew | 28 |
| the camera looked elsewhere | 17 |
| warned too late / in time, nothing listened | 4 / 3 |
| **the eyes saw nothing** | **0** |
| too little written down (mostly no recording) | 192 |

369 of 480 were off at the first try. Limits: without a recording only the first and third cause can be seen, so their share is too high; older versions of the explorer are mixed in. `chains.py` takes the first row apart (notes only).
The practice land shows the same without eyes: 29 of 68 recoveries are such links (43 %; here 39 %).
