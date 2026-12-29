# Enemy eyes: find monsters in the picture

**State (2026-12-27): built and tested on made-up pictures only. No real game picture was ever tried.** It only reports.
Nothing walks or fights because of it. Game pictures, labels and weights stay on the PC (`.dev-data/`, never committed or uploaded).

1. **`healthbar.py`** finds the red bar above a monster by colour and shape. Quick, no training, but a monster without a bar is
   not seen. Its numbers come from one real bar.
   Get pictures with `drive_explore.py --pictures 150` (one every 2 s, whatever is seen), look at the overviews from `sheet`, write down
   the numbers with a bar, and let `sort` make the two folders. Then 50 with a bar and 50 without go into `check`: 80% found and at most 2% wrong. **Without that pass nothing fights.**
2. **`eyes.py train`** teaches a small network the whole monster, bar or not.
   - Pictures: 8 places or more, also evening and rain, and at least as many without a monster as with one. About 1 picture a second.
   - A picture series has the same `series` name and its time in `t`, so false alarms a minute can be counted.
   - Draw a box around the whole monster. Too far or half hidden: put it under `unsure`. The bar finder can propose where to look; a person checks every box.
   - Add `"light"` (day, evening, rain) and `"bar": true` when a health bar or red mark is in the picture. Then `check` also reports the
     precision, each light and place alone, and how many seconds before the bar she saw the monster. **The rule below does not change.**
3. **`eyes.py check`** once, on places that were never used for training or choosing.

**The rule, written before any result:** monsters in boxes at least 4% of the picture high: 80% found. At most 1 false alarm a
minute. At most 100 ms a picture. And enough to judge: at least 50 monsters, 5 minutes and 3 new places. Otherwise it is not passed.

```
python devtools/enemy_eyes/healthbar.py find picture.png
python devtools/enemy_eyes/healthbar.py check --with-bar .dev-data/enemy_eyes/bar --without .dev-data/enemy_eyes/no-bar
python devtools/enemy_eyes/eyes.py train --data .dev-data/enemy_eyes/data --out .dev-data/enemy_eyes/model --device cuda
python devtools/enemy_eyes/eyes.py check --data .dev-data/enemy_eyes/new-places --weights .dev-data/enemy_eyes/model/eyes.pt --device cuda
```
