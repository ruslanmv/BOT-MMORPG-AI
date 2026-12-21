"""G03 part 2: keep the wings level for a minute through repeated gusts (development only).

One continuous 60 s flight per controller and seed. Every 8 s a gust holds the ailerons at
+-0.5 for 2 s (the same sequence for every controller of a seed); the rest of the time the
controller flies the ailerons. Elevator: the same classical height hold for everyone.

* ``ai``        the published banking model, ailerons from FlightGear's screenshot only
* ``hands_off`` no aileron input
* ``classical`` P controller on the true roll (privileged reference)

Before each run a classical hold levels the plane for a few seconds, so every run starts calm.
Score: share of time with |roll| <= 10 deg (gust seconds included) and the worst roll.
Pass rule (pre-declared in docs/g03-flightgear-pilot.md, part 2): ai >= hands_off + 0.25 and >= 0.50.

    xvfb-run -a -s "-screen 0 1280x800x24" .venv/bin/python devtools/sim_games/fg_steady.py \\
        --bundle B --airport KSQL --seeds 1,2,3 --out .dev-data/sims/runs/g03b-KSQL
"""

from __future__ import annotations

import argparse
import io
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from fg_pilot import AILERON  # noqa: E402  (bank_left -> +0.35, level 0, bank_right -> -0.35)
from fg_run import FG  # noqa: E402

LEVEL_DEG, RUN_S, GUST_EVERY, GUST_S = 10.0, 60.0, 8.0, 2.0


def gust_plan(seed: int) -> list:
    """(start second, aileron) for each gust of a run: the same for every controller."""
    rnd = random.Random(seed)
    return [
        (t, rnd.choice([-0.5, 0.5])) for t in range(4, int(RUN_S) - 2, int(GUST_EVERY))
    ]


def gust_at(plan: list, t: float):
    for start, a in plan:
        if start <= t < start + GUST_S:
            return a
    return None


def main(argv=None) -> int:
    import numpy as np
    import torch
    from PIL import Image

    from bot_mmorpg.plugins.ai_training import export as ex

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--bundle", required=True)
    p.add_argument("--airport", required=True)
    p.add_argument("--time-of-day", default="noon")
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--modes", default="ai,hands_off,classical")
    p.add_argument("--port", type=int, default=5600)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model, man = ex.load_bundle(Path(a.bundle))
    model.eval()
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]
    with torch.no_grad():
        model(torch.zeros(1, 3, h, w))  # warm-up

    def ai_aileron(img: bytes) -> float:
        rgb = np.asarray(Image.open(io.BytesIO(img)).convert("RGB").resize((w, h)))
        with torch.no_grad():
            x = torch.from_numpy(rgb.copy()[None]).permute(0, 3, 1, 2).float().div(255)
            return AILERON[classes[int(model(x)[0].argmax())]]

    fg = FG(a.airport, a.time_of_day, a.port, out / "fg.log")
    runs = []

    def hold(st_roll):
        return round(max(-0.35, min(0.35, -0.03 * st_roll)), 3)

    def step_elevator():
        o = fg.node("orientation")
        roll, pitch = float(o.get("roll-deg") or 0), float(o.get("pitch-deg") or 0)
        alt = float(fg.get("position/altitude-ft") or 3000)
        want = max(-4.0, min(8.0, 3.0 + 0.004 * (3000 - alt)))
        fg.set(
            "controls/flight/elevator",
            round(max(-0.4, min(0.4, 0.05 * (pitch - want))), 3),
        )
        return roll, alt

    try:
        for seed in [int(s) for s in a.seeds.split(",") if s.strip()]:
            plan = gust_plan(seed)
            for mode in [m.strip() for m in a.modes.split(",") if m.strip()]:
                t_end = time.monotonic() + 6  # calm start: classical levelling
                while time.monotonic() < t_end:
                    roll, _ = step_elevator()
                    fg.set("controls/flight/aileron", hold(roll))
                    time.sleep(0.1)
                t0, samples, level, worst, decisions = time.monotonic(), 0, 0, 0.0, 0
                while (t := time.monotonic() - t0) < RUN_S:
                    roll, _ = step_elevator()
                    g = gust_at(plan, t)
                    if g is not None:
                        ail = g
                    elif mode == "ai":
                        ail = ai_aileron(fg.screenshot())
                        decisions += 1
                    elif mode == "classical":
                        ail = hold(roll)
                    else:
                        ail = 0.0
                    fg.set("controls/flight/aileron", ail)
                    samples += 1
                    level += abs(roll) <= LEVEL_DEG
                    worst = max(worst, abs(roll))
                    if mode != "ai":
                        time.sleep(0.1)
                fg.set("controls/flight/aileron", 0.0)
                row = {"seed": seed, "mode": mode, "level_share": round(level / max(1, samples), 3),
                       "worst_roll": round(worst, 1), "samples": samples, "ai_decisions": decisions}  # fmt: skip
                runs.append(row)
                print(json.dumps(row), flush=True)
    finally:
        fg.close()

    def mean(mode, key):
        rs = [r[key] for r in runs if r["mode"] == mode]
        return round(sum(rs) / len(rs), 3) if rs else None

    summary = {
        "airport": a.airport, "time_of_day": a.time_of_day, "seeds": a.seeds,
        "note": "ailerons: ai from the picture only / none / classical on true roll; elevator: the "
                "same classical height hold for all",
        **{m: {"level_share": mean(m, "level_share"), "worst_roll": mean(m, "worst_roll")}
           for m in ("ai", "hands_off", "classical")},
        "runs": runs,
    }  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != "runs"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
