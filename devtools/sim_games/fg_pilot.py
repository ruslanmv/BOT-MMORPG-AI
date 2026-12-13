"""An AI pilot for FlightGear that flies the wings from the picture alone (development only).

Each round: a "gust" rolls the plane into a bank for a few seconds, then control goes
to the pilot. The pilot sees only FlightGear's screenshot, asks the banking model
(bank_left / level / bank_right) and moves the ailerons to level the wings. The
elevator uses a simple height hold so the test is about the wings only (said so in
every report). We measure, during control, the share of time the wings are within
10 degrees of level and how long it takes to get there, and compare with hands off.

    xvfb-run -a -s "-screen 0 1280x800x24" .venv/bin/python devtools/sim_games/fg_pilot.py \
        --bundle .dev-data/sims/autoteach-flightgear/premium/runs/JOB/bundle --airport KHAF \
        --rounds 8 --frames-out .dev-data/sims/runs/fg-pilot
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

from fg_run import FG  # noqa: E402

AILERON = {
    "bank_left": 0.35,
    "level": 0.0,
    "bank_right": -0.35,
}  # roll back towards level
LEVEL_DEG = 10.0


def pilot(args) -> dict:
    import numpy as np
    import torch
    from PIL import Image

    from bot_mmorpg.plugins.ai_training import export as ex

    model, man = ex.load_bundle(Path(args.bundle))
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]
    rnd = random.Random(args.seed)
    out = Path(args.frames_out) if args.frames_out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    fg = FG(args.airport, args.time_of_day, args.port, Path(args.log))
    rounds, n = [], 0
    truth = open(out / "truth.jsonl", "w") if out else None
    try:
        for rd in range(args.rounds):
            for mode in ("ai", "hands_off"):
                # the gust: hold a bank for a few seconds
                gust = rnd.choice([-0.5, 0.5])
                fg.set("controls/flight/aileron", gust)
                time.sleep(args.gust_s)
                fg.set("controls/flight/aileron", 0.0)
                t0 = time.monotonic()
                level_t, samples, first_level = 0, 0, None
                while time.monotonic() - t0 < args.control_s:
                    img = fg.screenshot()
                    o = fg.node("orientation")
                    roll, pitch = (
                        float(o.get("roll-deg") or 0),
                        float(o.get("pitch-deg") or 0),
                    )
                    alt = float(fg.get("position/altitude-ft") or 3000)
                    want = max(-4.0, min(8.0, 3.0 + 0.004 * (3000 - alt)))
                    fg.set(
                        "controls/flight/elevator",
                        round(max(-0.4, min(0.4, 0.05 * (pitch - want))), 3),
                    )
                    said = None
                    if mode == "ai":
                        rgb = np.asarray(
                            Image.open(io.BytesIO(img)).convert("RGB").resize((w, h))
                        )
                        with torch.no_grad():
                            p = torch.softmax(
                                model(
                                    torch.from_numpy(rgb[None])
                                    .permute(0, 3, 1, 2)
                                    .float()
                                    .div(255)
                                ),
                                1,
                            )[0]
                        said = classes[int(p.argmax())]
                        fg.set("controls/flight/aileron", AILERON[said])
                    samples += 1
                    if abs(roll) <= LEVEL_DEG:
                        level_t += 1
                        if first_level is None:
                            first_level = round(time.monotonic() - t0, 1)
                    if out and mode == "ai":
                        name = f"frame_{n:05d}.jpg"
                        (out / name).write_bytes(img)
                        truth.write(
                            json.dumps(
                                {
                                    "frame": name,
                                    "round": rd,
                                    "roll": round(roll, 1),
                                    "ai": said,
                                }
                            )
                            + "\n"
                        )
                        n += 1
                fg.set("controls/flight/aileron", 0.0)
                rounds.append(
                    {"round": rd, "mode": mode, "gust": gust, "level_share": round(level_t / max(1, samples), 3),
                     "seconds_to_level": first_level, "samples": samples}
                )  # fmt: skip
                print(json.dumps(rounds[-1]), flush=True)
    finally:
        fg.close()
        if truth:
            truth.close()

    def summary(mode):
        rs = [r for r in rounds if r["mode"] == mode]
        got = [r["seconds_to_level"] for r in rs if r["seconds_to_level"] is not None]
        return {
            "rounds": len(rs),
            "level_share": round(
                sum(r["level_share"] for r in rs) / max(1, len(rs)), 3
            ),
            "leveled_rounds": len(got),
            "median_seconds_to_level": sorted(got)[len(got) // 2] if got else None,
        }

    return {
        "airport": args.airport,
        "time_of_day": args.time_of_day,
        "note": "the AI moves the ailerons from the picture only; the elevator uses a simple height hold",
        "ai": summary("ai"),
        "hands_off": summary("hands_off"),
        "rounds": rounds,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--bundle", required=True)
    p.add_argument("--airport", default="KHAF")
    p.add_argument("--time-of-day", default="afternoon")
    p.add_argument("--rounds", type=int, default=6)
    p.add_argument("--gust-s", type=float, default=4.0)
    p.add_argument("--control-s", type=float, default=15.0)
    p.add_argument("--port", type=int, default=5483)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--frames-out", default="")
    p.add_argument("--log", default="/tmp/fg-pilot.log")
    args = p.parse_args(argv)
    res = pilot(args)
    print(json.dumps({k: v for k, v in res.items() if k != "rounds"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
