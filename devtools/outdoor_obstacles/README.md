# Obstacle detector: "is this way open?"

Owner of this folder: the AI Video Studio session ([work board](../../docs/genshin-work-board.md)). Why and how: [toolbox](../../docs/genshin-toolbox.md).

**Part 1, done and tested only in the pretend world (2026-12-27): the walk labels the pictures.** The explorer knows which key it held; a moment later the minimap says
what came of it. So every picture gets a label for free: `open`, `blocked`, `climb` or `water`. Unsure means no label.

| File | What |
|---|---|
| `tries.py` | the recorder: small pictures (448 x 256) and `tries.jsonl`, only in a folder under `.dev-data` |
| `check.py` | counts, places, broken files, and a sheet of pictures to look at before any training |

```bash
python devtools/outdoor_map/drive_explore.py ... --out <folder> --tries mondstadt       # the PC, after the patch
python devtools/outdoor_obstacles/check.py <folder>/tries --sheet <folder>/sheet.jpg
```

**Measured in the pretend world** against the true rocks: inside the walking explorer, areas 353-361, 206 of 206 "open" and 10 of 10 "blocked" labels right. One look costs about
1 ms, 12 ms at worst. "blocked" is rare (about one in twenty), because the explorer avoids walls: many runs are needed.
**Not shown:** `climb` and `water` were only tried with made-up looks. In the game, `climb` also catches menus, swimming and cut scenes, because it only means "not walking
normally": look at the sheet and take those out.

**A finding for the explorer:** `detect.Walk` looks back over 1.5 s, but it is not emptied when the keys change. After a turn it can say "stuck" or even "wall" while the
character walks freely. The recorder waits 1.5 s after each change of keys because of that.

**Next:** at least 1,000 labelled pictures from 5 places, 200 of them not open. Then the training script and its rule, written before the first training: whole places kept apart,
and better than always answering "open".

## Are the eyes right in the game? One person, 120 pictures, about ten minutes
`looked_at.py` ([rule](looked_at.py) in its head, written before any picture was picked): it takes saved pictures and recordings, asks the eyes about the way straight ahead, and lays 60 "closed" and 60 "open" ones on
20 numbered pages in a mixed order. The person writes c, o or ? for each; **what the eyes had said stays hidden until all are marked.** Then 50 + 50 are counted (10 of each are spares for "?").
It passes with 40 of 50 right for both, from at least 8 runs, and prints the text for the approval file. It writes none.
Only straight ahead: the 45-degree ways lie at or outside the edge of the picture. This is one more condition, it does not take the place of [GENSHIN_RULE.md](GENSHIN_RULE.md).
Tried here on Luanti pictures: 120 from 86 runs in 26 seconds, 43 ms a look (4 cores, two of them busy).
**The sides, too:** `pick --sides` (a second `--out`) takes runs with `--pictures` and `steps.jsonl`: the eyes judge the way 45 degrees to the side, the person sees the picture after she turned there. Tested on made-up runs only, no real run was here.
**Changed 2026-12-28, before any side picture of the game was picked or counted:** a turn may be 45 degrees +-15 (was 10), within 4 map pixels (was 3), and two turns of one run 4 s apart (was 8): with the first numbers a 90 s practice run gave about half a turn.
The explorer itself takes everything within 23 degrees for the same way. The rule is the same: 40 of 50 right for both answers, from at least 8 runs, at most 12 pictures of one run for one answer.
**2026-12-28, 22:05 UTC, the owner:** no more pictures are put to people for marking; the tools stay. The side pictures (112, from 28 runs) are picked and wait. No approval file, the way eyes stay off.
