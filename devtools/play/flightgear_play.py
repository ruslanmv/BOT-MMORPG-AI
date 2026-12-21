"""FlightGear play package: the frozen banking model flies the ailerons, with per-step logs and a screen recording.

The model is the published ``ruslanmv/autoteach-flightgear-bank`` (bundle job_348035b134d1) that passed the G03
part-2 steady-flight test (docs/g03-flightgear-pilot.md: 9 runs at KSQL/KHWD/KNUQ, ai level share 0.570 vs
hands-off 0.056, PASS). Nothing is retrained or re-selected: this replays the same 60 s task as
``devtools/sim_games/fg_steady.py`` (same gust plan per seed, same elevator height hold, same 800x450 window the
model was trained on) and writes:

* ``play-events-<airport>-<seed>.jsonl`` (``play-events.v1``): one line per control step with wall time, whether a
  gust is forcing the ailerons, the aileron sent, the model's class/confidence/probabilities (when it decided),
  true roll / pitch / altitude (evaluator only, never shown to the model) and the level share so far;
* ``summary.json``: level share and worst roll per run, next to the recorded G03 numbers;
* ``<airport>-<seed>.mp4``: the screen while the AI flies (x11grab of the virtual display).

FlightGear runs in real time and the AI decides about once a second from FlightGear's screenshot, so a re-run is
close to, not identical with, the recorded score (stated in the manifest).

    Xvfb :94 -screen 0 800x450x24 &
    DISPLAY=:94 .venv/bin/python devtools/play/flightgear_play.py run --bundle B --airport KSQL --time-of-day noon \\
        --seeds 1 --out OUT
"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO / "devtools" / "sim_games"), str(REPO / "src")]

from fg_pilot import AILERON  # noqa: E402
from fg_run import FG  # noqa: E402
from fg_steady import GUST_S, LEVEL_DEG, RUN_S, gust_at, gust_plan  # noqa: E402

SCHEMA = "play-events.v1"


def run(a) -> dict:
    import numpy as np
    import torch
    from PIL import Image

    from bot_mmorpg.plugins.ai_training import export as ex

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model, man = ex.load_bundle(Path(a.bundle))
    model.eval()
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]
    with torch.no_grad():
        model(torch.zeros(1, 3, h, w))  # warm-up

    def decide(img: bytes) -> dict:
        rgb = np.asarray(Image.open(io.BytesIO(img)).convert("RGB").resize((w, h)))
        with torch.no_grad():
            x = torch.from_numpy(rgb.copy()[None]).permute(0, 3, 1, 2).float().div(255)
            p = torch.softmax(model(x)[0], 0).tolist()
        k = int(max(range(len(p)), key=p.__getitem__))
        return {"class": classes[k], "confidence": round(p[k], 4),
                "probabilities": {c: round(v, 4) for c, v in zip(classes, p)}}  # fmt: skip

    fg = FG(a.airport, a.time_of_day, a.port, out / "fg.log")
    results = []

    def hold(r):
        return round(max(-0.35, min(0.35, -0.03 * r)), 3)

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

    try:
        for seed in [int(s) for s in a.seeds.split(",") if s.strip()]:
            plan = gust_plan(seed)
            t_end = (
                time.monotonic() + 6
            )  # calm start: classical levelling, as in fg_steady.py
            while time.monotonic() < t_end:
                roll, _, _ = step_elevator()
                fg.set("controls/flight/aileron", hold(roll))
                time.sleep(0.1)
            name = f"{a.airport}-{seed}"
            rec = None
            if a.video and os.environ.get("DISPLAY"):
                rec = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "x11grab", "-framerate", "30",
                                        "-video_size", a.video_size, "-i", os.environ["DISPLAY"], "-t", str(RUN_S),
                                        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                                        str(out / f"{name}.mp4")])  # fmt: skip
            rows, samples, level, worst, step = [], 0, 0, 0.0, 0
            rows.append({"schema": SCHEMA, "kind": "safety", "step": 0, "event": "reset",
                         "data": {"airport": a.airport, "time_of_day": a.time_of_day, "seed": seed,
                                  "gust_plan": plan, "gust_s": GUST_S}})  # fmt: skip
            t0 = time.monotonic()
            while (t := time.monotonic() - t0) < RUN_S:
                roll, pitch, alt = step_elevator()
                g = gust_at(plan, t)
                d = None
                if g is not None:
                    ail = g
                else:
                    d = decide(fg.screenshot())
                    ail = AILERON[d["class"]]
                fg.set("controls/flight/aileron", ail)
                samples += 1
                level += abs(roll) <= LEVEL_DEG
                worst = max(worst, abs(roll))
                rows.append({"schema": SCHEMA, "kind": "decision" if d else "gust", "step": step,
                             "t_wall": round(t, 3), "gust": g, "action": {"aileron": ail, "elevator": "height hold"},
                             "decision": d, "truth": {"roll_deg": round(roll, 2), "pitch_deg": round(pitch, 2),
                                                       "altitude_ft": round(alt)},
                             "level_share_so_far": round(level / samples, 4)})  # fmt: skip
                step += 1
                if g is not None:
                    time.sleep(0.1)
            fg.set("controls/flight/aileron", 0.0)
            rows.append(
                {
                    "schema": SCHEMA,
                    "kind": "safety",
                    "step": step,
                    "event": "release",
                    "data": {},
                }
            )
            if rec:
                rec.wait(timeout=RUN_S + 30)
            row = {"airport": a.airport, "seed": seed, "level_share": round(level / max(1, samples), 3),
                   "worst_roll": round(worst, 1), "samples": samples,
                   "ai_decisions": sum(1 for r in rows if r["kind"] == "decision")}  # fmt: skip
            rows.append({"schema": SCHEMA, "kind": "result", **row})
            with open(out / f"play-events-{name}.jsonl", "w") as f:
                for x in rows:
                    f.write(json.dumps(x) + "\n")
            results.append(row)
            print(json.dumps(row), flush=True)
    finally:
        fg.close()
    recorded = json.loads(
        (REPO / "docs" / "g03-results" / f"steady-{a.airport}.json").read_text()
    )
    rec_ai = {
        r["seed"]: r["level_share"] for r in recorded["runs"] if r["mode"] == "ai"
    }
    summary = {"schema": "play-summary.v1", "game": "flightgear", "airport": a.airport,
               "time_of_day": a.time_of_day, "results": results,
               "recorded_g03_ai": {str(s): rec_ai.get(s) for s in [r["seed"] for r in results]},
               "note": "real-time simulator: a re-run is close to, not identical with, the recorded score"}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def package(a) -> dict:
    """Play package: weights + play_manifest (G03 part-2 evidence, per-run results) + play logs."""
    out = Path(a.out)
    (out / "play-events").mkdir(parents=True, exist_ok=True)
    for f in ("model.pth", "student_manifest.json"):
        shutil.copyfile(Path(a.bundle) / f, out / f)
    for d in a.logs:
        for f in sorted(Path(d).glob("play-events-*.jsonl")):
            shutil.copyfile(f, out / "play-events" / f.name)
    man = json.loads((Path(a.bundle) / "student_manifest.json").read_text())
    results, runs = {"ai": {}, "hands_off": {}, "classical": {}}, []
    for apt in ("KSQL", "KHWD", "KNUQ"):
        d = json.loads(
            (REPO / "docs" / "g03-results" / f"steady-{apt}.json").read_text()
        )
        for r in d["runs"]:
            results[r["mode"]][f"{apt}-{r['seed']}"] = r["level_share"]
            runs.append({**r, "airport": apt, "time_of_day": d["time_of_day"]})
    mean = {m: round(sum(v.values()) / len(v), 3) for m, v in results.items()}
    verdict = (
        "PASS"
        if (mean["ai"] >= mean["hands_off"] + 0.25 and mean["ai"] >= 0.50)
        else "FAIL"
    )
    manifest = {
        "schema": "play-package.v1", "kind": "runnable", "game_id": "flightgear",
        "game": "FlightGear 2020.3 (GPL-2.0), Cessna 172P, chase view",
        "adapter": {"id": "flightgear-httpd", "code": "devtools/sim_games/fg_run.py (local property server, loopback)"},
        "observation": {"image": "FlightGear screenshot of the 800x450 window", "input_size": man["preprocessing"]["input_shape"][:2]},
        "action_space": [{"name": "aileron", "low": -0.35, "high": 0.35, "from": "model (3 classes)",
                          "classes": AILERON},
                         {"name": "elevator", "from": "classical height hold (same for every controller)"}],
        "controller": {"kind": "hybrid", "note": "the model flies the ailerons from the picture; elevator is a simple "
                                                  "height hold; gusts force the ailerons 2 s of every 8 s"},
        "safety": {"run_s": RUN_S, "controls_released_on_exit": True, "local_only": True},
        "evidence": {
            "metric": "level share: share of the 60 s flight with |roll| <= 10 deg (gust seconds included)",
            "pass_rule": "ai >= hands_off + 0.25 and ai >= 0.50 (pre-declared, docs/g03-flightgear-pilot.md part 2)",
            "seeds": sorted(results["ai"]), "results": results, "means": mean, "verdict": verdict,
            "runs": runs, "doc": "docs/g03-flightgear-pilot.md",
            "reproducibility": "real-time simulator; a re-run is close to, not identical with, the recorded score",
            "play_logs": "play-events/play-events-<airport>-<seed>.jsonl (play-events.v1, new re-runs)",
        },
        "rerun": "Xvfb :94 -screen 0 800x450x24 & DISPLAY=:94 .venv/bin/python devtools/play/flightgear_play.py run "
                 "--bundle <this package> --airport KSQL --time-of-day noon --seeds 1 --out out/ --video",
        "requirements": {"apt": ["flightgear (2020.3)", "xvfb", "ffmpeg"], "pip": ["torch", "pillow"]},
    }  # fmt: skip
    (out / "play_manifest.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps({"package": str(out), "verdict": verdict, "means": mean}))
    return manifest


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--bundle", required=True)
    r.add_argument("--airport", default="KSQL")
    r.add_argument("--time-of-day", default="noon")
    r.add_argument("--seeds", default="1")
    r.add_argument("--port", type=int, default=5640)
    r.add_argument("--out", required=True)
    r.add_argument("--video", action="store_true")
    r.add_argument("--video-size", default="800x450")
    k = sub.add_parser("package")
    k.add_argument("--bundle", required=True)
    k.add_argument("--logs", nargs="*", default=[])
    k.add_argument("--out", required=True)
    a = p.parse_args(argv)
    (run if a.cmd == "run" else package)(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
