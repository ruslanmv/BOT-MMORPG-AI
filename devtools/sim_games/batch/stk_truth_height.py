"""STK "kart close ahead" truth: how many labels change if karts on another height level are
ignored (docs/stk-truth-height-check.md). Run from the repo root with the SuperTuxKart venv:
    .dev-data/sims/venv-stk/bin/python devtools/sim_games/batch/stk_truth_height.py [out.json]
"""

import sys
import json
import collections

sys.path.insert(0, "devtools/sim_games")
import pystk2
import stk_run

cfg = pystk2.GraphicsConfig.ld()
cfg.screen_width, cfg.screen_height = 320, 180
pystk2.init(cfg)
out = {}
for track in [
    "cocoa_temple",
    "ravenbridge_mansion",
    "xr591",
    "candela_city",
    "snowmountain",
    "sandtrack",
]:
    rc = pystk2.RaceConfig(track=track, num_kart=8, laps=3, seed=7, difficulty=1)
    rc.players[0].controller = pystk2.PlayerConfig.Controller.AI_CONTROL
    race = pystk2.Race(rc)
    race.start()
    st = pystk2.WorldState()
    c = collections.Counter()
    for step in range(1, 1501):
        race.step()
        if step < 60 or step % 2:
            continue
        st.update()
        k = st.karts[0]
        others = st.karts[1:]
        flat = stk_run.kart_scene(
            stk_run.karts_around(k.location, k.front, [o.location for o in others])
        )
        same = [o.location for o in others if abs(o.location[1] - k.location[1]) <= 3.0]
        with_y = stk_run.kart_scene(stk_run.karts_around(k.location, k.front, same))
        c["frames"] += 1
        c[f"flat={flat}"] += 1
        if flat != with_y:
            c[f"changed {flat}->{with_y}"] += 1
    race.stop()
    del race
    out[track] = dict(c)
    print(track, dict(c), flush=True)
json.dump(
    out,
    open(sys.argv[1] if len(sys.argv) > 1 else ".dev-data/claude/stk_height.json", "w"),
    indent=1,
)
