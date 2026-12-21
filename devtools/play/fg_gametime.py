"""FlightGear pilot, game-time variant (pre-declared 2026-12-21, for HD filming on a CPU-only machine).

Same task and pass rule as G03 part 2 (docs/g03-flightgear-pilot.md): one 60 s flight, a gust every 8 s holds the
ailerons at +-0.5 for 2 s (same plan per seed), the AI flies the ailerons from the screenshot only, elevator is the
same height hold for everyone. Differences, decided before any run:

* the simulator runs at ``--speed`` (0.25x) and everything (gusts, the 60 s, decisions) is timed on
  ``sim/time/elapsed-sec`` (game time), so a slow renderer can be filmed at 30 fps of game time;
* the AI decides once per 1.0 s of game time (the recorded real-time runs made ~1.1 decisions/s), so the slow-down
  gives it no extra decisions; the height hold also runs once per 0.1 s of game time;
* the window is 1280x720 (same 16:9 shape as 800x450; the screenshot is resized to the model input as before).

Pass rule (unchanged): ai level share >= hands_off + 0.25 and >= 0.50 over the 9 flights KSQL/KHWD/KNUQ x seeds 1-3.
The recorded real-time result stays the published evidence; this variant is reported next to it.

    Xvfb :95 -screen 0 1280x720x24 & DISPLAY=:95 .venv/bin/python devtools/play/fg_gametime.py \\
        --bundle B --airport KSQL --time-of-day noon --seeds 1,2,3 --modes ai,hands_off --out OUT [--video-seed 1]
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO / "devtools" / "sim_games"), str(REPO / "src")]

from fg_pilot import AILERON  # noqa: E402
from fg_run import FG  # noqa: E402
from fg_steady import LEVEL_DEG, RUN_S, gust_at, gust_plan  # noqa: E402

SCHEMA = "play-events.v1"
DECIDE_EVERY = 1.0  # s of game time between AI decisions
HOLD_EVERY = 0.1  # s of game time between height-hold updates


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
    p.add_argument("--modes", default="ai,hands_off")
    p.add_argument("--speed", type=float, default=0.25)
    p.add_argument("--port", type=int, default=5660)
    p.add_argument("--out", required=True)
    p.add_argument(
        "--video-seed",
        type=int,
        default=0,
        help="film the ai flight of this seed (0 = none)",
    )
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model, man = ex.load_bundle(Path(a.bundle))
    model.eval()
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]
    with torch.no_grad():
        model(torch.zeros(1, 3, h, w))

    def decide(img: bytes) -> dict:
        rgb = np.asarray(Image.open(io.BytesIO(img)).convert("RGB").resize((w, h)))
        with torch.no_grad():
            pr = torch.softmax(
                model(
                    torch.from_numpy(rgb.copy()[None])
                    .permute(0, 3, 1, 2)
                    .float()
                    .div(255)
                )[0],
                0,
            ).tolist()
        k = int(max(range(len(pr)), key=pr.__getitem__))
        return {
            "class": classes[k],
            "confidence": round(pr[k], 4),
            "probabilities": {c: round(v, 4) for c, v in zip(classes, pr)},
        }

    fg = FG(a.airport, a.time_of_day, a.port, out / "fg.log", geometry="1280x720")
    fg.set("sim/speed-up", a.speed)
    sim_t = lambda: float(fg.get("sim/time/elapsed-sec") or 0.0)  # noqa: E731

    def step_elevator():
        o = fg.node("orientation")
        roll, pitch = float(o.get("roll-deg") or 0), float(o.get("pitch-deg") or 0)
        alt = float(fg.get("position/altitude-ft") or 3000)
        want = max(-4.0, min(8.0, 3.0 + 0.004 * (3000 - alt)))
        fg.set(
            "controls/flight/elevator",
            round(max(-0.4, min(0.4, 0.05 * (pitch - want))), 3),
        )
        return roll, pitch, alt

    runs = []
    try:
        for seed in [int(s) for s in a.seeds.split(",") if s.strip()]:
            plan = gust_plan(seed)
            for mode in [m.strip() for m in a.modes.split(",") if m.strip()]:
                t_calm = (
                    sim_t() + 6
                )  # calm start: classical levelling for 6 s of game time
                while sim_t() < t_calm:
                    roll, _, _ = step_elevator()
                    fg.set(
                        "controls/flight/aileron",
                        round(max(-0.35, min(0.35, -0.03 * roll)), 3),
                    )
                    time.sleep(0.05)
                rec = None
                film = (
                    mode == "ai" and seed == a.video_seed and os.environ.get("DISPLAY")
                )
                if film:
                    rec = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "x11grab", "-framerate", f"{30 * a.speed:g}",
                                            "-video_size", "1280x720", "-i", os.environ["DISPLAY"], "-t", f"{RUN_S / a.speed:g}",
                                            "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-r", f"{30 * a.speed:g}",
                                            str(out / f"{a.airport}-{seed}-raw.mp4")])  # fmt: skip
                t0 = sim_t()
                rows, samples, level, worst = [], 0, 0, 0.0
                next_decide, next_hold, ail, step = 0.0, 0.0, 0.0, 0
                while (t := sim_t() - t0) < RUN_S:
                    if t < next_hold:
                        time.sleep(0.01)
                        continue
                    next_hold = t + HOLD_EVERY
                    roll, pitch, alt = step_elevator()
                    g = gust_at(plan, t)
                    d = None
                    if g is not None:
                        ail = g
                    elif mode == "ai" and t >= next_decide:
                        d = decide(fg.screenshot())
                        ail = AILERON[d["class"]]
                        next_decide = t + DECIDE_EVERY
                    elif mode == "hands_off":
                        ail = 0.0
                    elif (
                        g is None
                        and mode == "ai"
                        and gust_at(plan, t - HOLD_EVERY) is not None
                    ):
                        ail = 0.0  # gust just ended: neutral until the next decision
                    fg.set("controls/flight/aileron", ail)
                    samples += 1
                    level += abs(roll) <= LEVEL_DEG
                    worst = max(worst, abs(roll))
                    rows.append({"schema": SCHEMA, "kind": "decision" if d else ("gust" if g is not None else "hold"),
                                 "step": step, "t_game": round(t, 3), "gust": g, "action": {"aileron": ail},
                                 "decision": d, "truth": {"roll_deg": round(roll, 2), "pitch_deg": round(pitch, 2),
                                                          "altitude_ft": round(alt)},
                                 "level_share_so_far": round(level / samples, 4)})  # fmt: skip
                    step += 1
                fg.set("controls/flight/aileron", 0.0)
                if rec:
                    rec.wait(timeout=RUN_S / a.speed + 60)
                row = {"airport": a.airport, "seed": seed, "mode": mode, "level_share": round(level / max(1, samples), 3),
                       "worst_roll": round(worst, 1), "samples": samples,
                       "ai_decisions": sum(1 for r in rows if r["kind"] == "decision")}  # fmt: skip
                rows.append({"schema": SCHEMA, "kind": "result", **row})
                if mode == "ai":
                    with open(out / f"play-events-{a.airport}-{seed}.jsonl", "w") as f:
                        for x in rows:
                            f.write(json.dumps(x) + "\n")
                runs.append(row)
                print(json.dumps(row), flush=True)
    finally:
        fg.close()
    (out / "summary.json").write_text(json.dumps({"airport": a.airport, "time_of_day": a.time_of_day, "speed": a.speed,
                                                  "decide_every_game_s": DECIDE_EVERY, "runs": runs}, indent=1))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
