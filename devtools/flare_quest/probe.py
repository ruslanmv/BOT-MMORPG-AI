"""Flare quest v2 probe (docs/flare-quest-v2.md): new game, Arrival leg, then a key plan (e.g. "s:2,s+a:2") with a
screenshot after each step and the save file's map at the end. Run from the repo root:
  DISPLAY=:96 .venv/bin/python devtools/flare_quest/probe.py <out-folder> "<plan>"
"""

import sys
import time
import re
from pathlib import Path

sys.path.insert(0, "devtools/sim_games")
import flare_run

plan = [tuple(x.split(":")) for x in sys.argv[2].split(",")]  # e.g. "s:2,s:2,d:2"
home = Path(sys.argv[1])
fl = flare_run.Flare(display=":96", home=home)
try:
    fl.start()
    fl.load_character()
    fl._x("windowfocus", fl.wid)
    av = home / "data/flare/saves/empyrean/1/avatar.txt"
    fl.key("s", hold=4)
    fl.key("d", hold=4)
    time.sleep(2)
    for i, (k, sec) in enumerate(plan):
        if "+" in k:
            ks = k.split("+")
            [fl._x("keydown", x) for x in ks]
            time.sleep(float(sec))
            [fl._x("keyup", x) for x in ks]
        else:
            fl.key(k, hold=float(sec))
        fl.shot(home / f"s{i:02d}.png")
    time.sleep(1.5)
    print(re.search(r"spawn=.*", av.read_text()).group(0))
finally:
    for p in (fl.game, fl.xvfb):
        p and p.kill()
from PIL import Image  # noqa: E402 - only needed for the strip after the game closed

ims = [Image.open(home / f"s{i:02d}.png").resize((256, 192)) for i in range(len(plan))]
W = Image.new("RGB", (256 * min(6, len(ims)), 192 * ((len(ims) + 5) // 6)))
[W.paste(im, ((i % 6) * 256, (i // 6) * 192)) for i, im in enumerate(ims)]
W.save(home / "strip.png")
