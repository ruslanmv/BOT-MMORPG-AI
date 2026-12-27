import json, random, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from bot_mmorpg.plugins.ai_training.api import gateway_config_from_env
from bot_mmorpg.plugins.ai_training.gateway import OllaBridgeClient

run = Path(sys.argv[1])
per = int(sys.argv[2])
rows = [json.loads(l) for l in open(run / "truth.jsonl")]
rnd = random.Random(0)
classes = ["walking", "inventory", "character", "powers", "log", "game_menu"]
pick = [
    r for c in classes for r in rnd.sample([x for x in rows if x["scene"] == c], per)
]
rnd.shuffle(pick)
c = OllaBridgeClient(
    gateway_config_from_env("cloud", "free-fast", None, True, len(pick) + 4)
)
print("preflight", c.preflight().ok)
PROMPT = (
    "Screenshot of a fantasy action RPG. Which screen is showing? Choose one: "
    "walking (just the game world, no big panel), inventory (items grid), character (stats sheet), "
    "powers (skill tree), log (quest log), game_menu (paused menu with Continue / Save & Exit). "
    'Answer with JSON only, like {"label": "inventory"}.'
)
ok = tot = fails = 0
conf = {}
served = {}
t0 = time.time()
for r in pick:
    img = np.asarray(Image.open(run / r["frame"]).convert("RGB").resize((320, 240)))
    try:
        ans = c.chat(c.image_message(PROMPT, img), max_tokens=40)
    except Exception as e:
        fails += 1
        print("fail", type(e).__name__, str(e)[:90])
        continue
    got = next((k for k in classes if f'"{k}"' in ans), "?")
    served[c.last_served_model] = served.get(c.last_served_model, 0) + 1
    tot += 1
    ok += got == r["scene"]
    if got != r["scene"]:
        conf[f"{r['scene']}->{got}"] = conf.get(f"{r['scene']}->{got}", 0) + 1
print(
    json.dumps(
        {
            "asked": len(pick),
            "answered": tot,
            "correct": ok,
            "accuracy": round(ok / max(tot, 1), 3),
            "mistakes": conf,
            "served": served,
            "failures": fails,
            "requests": c.requests_used,
            "seconds": round(time.time() - t0, 1),
        }
    )
)
