"""Score AI scene labels on MetaDrive frames against simulator truth (free route only)."""

import json, random, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from bot_mmorpg.plugins.ai_training.api import gateway_config_from_env
from bot_mmorpg.plugins.ai_training.gateway import OllaBridgeClient

run = Path(sys.argv[1])
n_each = int(sys.argv[2]) if len(sys.argv) > 2 else 15
rows = [json.loads(l) for l in open(run / "truth.jsonl")]


def gap_label(r):
    a = [p[0] for p in r["nearby"] if p[0] > 0 and abs(p[1]) <= 5.5]
    m = min(a) if a else 99
    return "car_close" if m <= 12 else ("road_clear" if m > 40 else "unsure")


for r in rows:
    r["scene"] = gap_label(r)
rnd = random.Random(0)
ahead = [r for r in rows if r["scene"] == "car_close"]
clear = [r for r in rows if r["scene"] == "road_clear"]
pick = rnd.sample(ahead, min(n_each, len(ahead))) + rnd.sample(
    clear, min(n_each, len(clear))
)
rnd.shuffle(pick)
cfg = gateway_config_from_env("cloud", "free-fast", None, True, len(pick) + 4)
c = OllaBridgeClient(cfg)
pf = c.preflight()
print("preflight", pf.ok, pf.image_input)
PROMPT = (
    "This is the view from behind our car in a driving game. Is another car CLOSE ahead "
    "(within about 12 meters, roughly 2-3 car lengths) in our lane or the lane right next to it? "
    'Answer with JSON only: {"label": "car_close"} or {"label": "road_clear"}.'
)
ok = tot = 0
conf = {}
served = {}
t0 = time.time()
fails = 0
for r in pick:
    img = np.asarray(Image.open(run / r["frame"]).convert("RGB"))
    try:
        ans = c.chat(c.image_message(PROMPT, img), max_tokens=40)
    except Exception as e:
        fails += 1
        print("fail", type(e).__name__, str(e)[:80])
        continue
    got = (
        "car_close"
        if "car_close" in ans
        else ("road_clear" if "road_clear" in ans else "?")
    )
    served[c.last_served_model] = served.get(c.last_served_model, 0) + 1
    tot += 1
    ok += got == r["scene"]
    conf[(r["scene"], got)] = conf.get((r["scene"], got), 0) + 1
print(
    json.dumps(
        {
            "asked": len(pick),
            "answered": tot,
            "correct": ok,
            "accuracy": round(ok / max(tot, 1), 3),
            "confusion": {f"{a}->{b}": v for (a, b), v in sorted(conf.items())},
            "served": served,
            "failures": fails,
            "requests": c.requests_used,
            "seconds": round(time.time() - t0, 1),
        }
    )
)
