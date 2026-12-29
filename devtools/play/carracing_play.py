"""CarRacing play package: run the frozen student (it really drives) and log every step (dev only).

The student is the G05 v1 model that passed its pre-declared closed-loop final test (tracks 300-309,
docs/g05-carracing-driving.md). This tool does NOT retrain or re-select anything: it replays that frozen
model through the same G04 safe control loop (devtools/sim_games/cr_drive.py) and writes, per track:

* ``play-events-<seed>.jsonl`` (``play-events.v1``): one line per decision with the step, game time, the
  action sent, the model's steering class, its confidence and all class probabilities, the track progress
  and grass share so far; safety events (reset, release, stop, watchdog) from the control loop are merged in.
* ``summary.json``: per-track progress, grass share and steps (must reproduce the G05 final test).
* optionally an .mp4 of one track at real game speed (1280x720 for filming).

    PY=.dev-data/sims/venv-metadrive/bin/python   # gymnasium[box2d] + torch
    $PY devtools/play/carracing_play.py run --bundle PACKAGE_DIR --seeds 300-309 --out OUT [--video OUT/track301.mp4]
    $PY devtools/play/carracing_play.py package --bundle BUNDLE --final OUT --out PACKAGE_DIR
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO / "devtools" / "sim_games"), str(REPO / "src")]

import cr_drive as crd  # noqa: E402
from bot_mmorpg.plugins import gameplay as gp  # noqa: E402

SCHEMA = "play-events.v1"
SMOOTH_V2 = {"previous_weight": 0.7, "max_step": 0.05}  # frozen before the v2 finals
GAME_STEPS_PER_S = 50  # CarRacing runs at 50 steps per second of game time


def decide(student: crd.Student, image, smooth: dict = None) -> Dict[str, Any]:
    """The student's decision with its confidence (same picture path as Student.steer)."""
    import numpy as np
    from PIL import Image

    x = np.asarray(
        Image.fromarray(np.ascontiguousarray(image)).resize((student.w, student.h))
    )
    t = student.torch.from_numpy(x.copy()[None]).permute(0, 3, 1, 2).float().div(255)
    with student.torch.no_grad():
        p = student.torch.softmax(student.model(t)[0], 0).tolist()
    k = int(max(range(len(p)), key=p.__getitem__))
    cls = student.classes[k]
    steer = student.bins[cls]
    if (
        smooth is not None
    ):  # v2: classes blended by confidence, then eased (cr_drive student_smooth)
        wanted = float(sum(v * student.bins[c] for v, c in zip(p, student.classes)))
        steer = smooth["steer"] = crd.smooth_steer(
            smooth["steer"], wanted, smooth["previous_weight"], smooth["max_step"], 0.0
        )
    return {"steer": steer, "class": cls, "confidence": round(p[k], 4),
            "probabilities": {c: round(v, 4) for c, v in zip(student.classes, p)}}  # fmt: skip


def run(args) -> dict:
    ad = crd.CarRacingAdapter()
    student = crd.Student(Path(args.bundle))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for k, seed in enumerate(crd.parse_seeds(args.seeds)):
        rows: List[dict] = []
        ad.video = [] if (args.video and k == 0) else None
        smooth = {"steer": 0.0, **SMOOTH_V2} if args.smooth else None

        def pol(obs: gp.Observation) -> Dict[str, float]:
            st = ad.status()
            d = decide(student, obs.image, smooth)
            action = {"steer": d["steer"], **crd.speed_rule(obs.info["speed"])}
            rows.append({"schema": SCHEMA, "kind": "decision", "step": obs.frame_id,
                         "t_game": round(obs.frame_id / GAME_STEPS_PER_S, 3), "action": action,
                         "decision": {k2: d[k2] for k2 in ("class", "confidence", "probabilities")},
                         "speed": round(obs.info["speed"], 3), "progress": st["progress"],
                         "grass_share": st["grass_share"]})  # fmt: skip
            return action

        tmp = out / f".loop-{seed}.jsonl"
        rec = gp.EventRecorder(tmp)
        loop = gp.ControlLoop(ad, pol, "hybrid", rec, max_steps=crd.STEPS + 5)
        r = loop.run(seed, "drive")
        rec.close()
        safety = [json.loads(line) for line in tmp.read_text().splitlines()]
        tmp.unlink()
        for e in safety:
            if e.get("kind") != "action":
                rows.append({"schema": SCHEMA, "kind": "safety", "step": e.get("frame"), "event": e.get("kind"),
                             "data": e.get("data", {})})  # fmt: skip
        row = {"seed": seed, "reason": r["reason"], **r["status"]}
        rows.append({"schema": SCHEMA, "kind": "result", **row})
        with open(out / f"play-events-{seed}.jsonl", "w") as f:
            for x in rows:
                f.write(json.dumps(x) + "\n")
        results.append(row)
        print(json.dumps(row), flush=True)
        if ad.video:
            crd.write_video(ad.video, Path(args.video), f"student · track {seed}", row)
            ad.video = None
    ad.env.close()
    n = len(results)
    summary = {"schema": "play-summary.v1", "game": "carracing", "controller": "hybrid", "tracks": n,
               "mean_progress": round(sum(r["progress"] for r in results) / n, 4),
               "mean_grass_share": round(sum(r["grass_share"] for r in results) / n, 4),
               "laps": sum(r["lap"] for r in results), "results": results}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def package(args) -> dict:
    """Assemble the play package folder: weights + manifests + final-test play logs."""
    final = Path(args.final)
    summ = json.loads((final / "summary.json").read_text())
    base = REPO / ".dev-data" / "sims" / "runs" / "crd-final"
    baselines = {c: json.loads((base / f"summary-{c}.json").read_text())
                 for c in ("straight", "random", "teacher")}  # fmt: skip
    out = Path(args.out)
    (out / "play-events").mkdir(parents=True, exist_ok=True)
    for f in ("model.pth", "student_manifest.json"):
        shutil.copyfile(Path(args.bundle) / f, out / f)
    for f in sorted(final.glob("play-events-*.jsonl")):
        shutil.copyfile(f, out / "play-events" / f.name)
    mp = summ["mean_progress"]
    straight = baselines["straight"]["mean_progress"]
    verdict = (
        "PASS"
        if (mp >= straight + 0.25 and mp >= 0.40 and summ["mean_grass_share"] <= 0.25)
        else "FAIL"
    )
    manifest = {
        "schema": "play-package.v1",
        "kind": "runnable",
        "game_id": "carracing",
        "game": "CarRacing-v3 (Gymnasium, MIT)",
        "adapter": {"id": "carracing", "version": gp.ADAPTER_VERSION, "code": "devtools/sim_games/cr_drive.py"},
        "observation": {"image": "top 84 rows of the 96x96 game picture", "resize_to": "model input size"},
        "action_space": [{"name": "steer", "low": -1, "high": 1, "from": "model (5 steering classes)"},
                         {"name": "gas", "low": 0, "high": 1, "from": "shared speed rule"},
                         {"name": "brake", "low": 0, "high": 1, "from": "shared speed rule"}],
        "controller": "hybrid",
        "controller_note": "the model steers from the picture; speed is a simple shared rule (same for all baselines)",
        "safety": {"max_steps": crd.STEPS, "max_decision_s": 0.5, "frozen_picture_stop": True,
                   "controls_released_on_exit": True},
        "evidence": {
            "pass_rule": "mean track covered >= straight + 0.25 and >= 0.40; mean grass share <= 0.25 (pre-declared)",
            "final_test_tracks": [r["seed"] for r in summ["results"]],
            "student": {"mean_progress": mp, "mean_grass_share": summ["mean_grass_share"], "laps": summ["laps"]},
            "baselines": {c: {"mean_progress": b["mean_progress"], "mean_grass_share": b["mean_grass_share"]}
                          for c, b in baselines.items()},
            "verdict": verdict,
            "doc": "docs/g05-carracing-driving.md",
            "play_logs": "play-events/play-events-<track>.jsonl (play-events.v1)",
        },
        "rerun": ".dev-data/sims/venv-metadrive/bin/python devtools/play/carracing_play.py run "
                 "--bundle <this package> --seeds 301 --out out/ --video out/track301.mp4",
        "requirements": {"python": ">=3.10", "pip": ["gymnasium[box2d]==1.2.0", "torch"]},
    }  # fmt: skip
    # Fields the AI Video Studio play pipeline reads (additive; same facts as above).
    man = json.loads((Path(args.bundle) / "student_manifest.json").read_text())
    per_seed = {
        c: {str(r["seed"]): r["progress"] for r in b["results"]}
        for c, b in baselines.items()
    }
    per_seed["student"] = {str(r["seed"]): r["progress"] for r in summ["results"]}
    ev = manifest["evidence"]
    ev["metric"] = (
        "track covered in 1000 steps (share of track tiles), higher is better"
    )
    ev["seeds"] = ev["final_test_tracks"]
    ev["results"] = per_seed
    ev["grass_share"] = {"student": {str(r["seed"]): r["grass_share"] for r in summ["results"]},
                         **{c: {str(r["seed"]): r["grass_share"] for r in b["results"]} for c, b in baselines.items()}}  # fmt: skip
    manifest["observation"]["input_size"] = man["preprocessing"]["input_shape"][:2]
    manifest["action_space"][0]["steer_classes"] = {
        c: crd.STEER_BINS[c] for c in man["label_schema"]["classes"]
    }
    manifest["controller"] = {"kind": "hybrid", "note": manifest.pop("controller_note")}
    (out / "play_manifest.json").write_text(json.dumps(manifest, indent=1))
    print(
        json.dumps(
            {
                "package": str(out),
                "verdict": verdict,
                "mean_progress": mp,
                "straight": straight,
            }
        )
    )
    return manifest


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument(
        "--bundle", required=True, help="play package folder or model bundle"
    )
    r.add_argument("--seeds", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--video")
    r.add_argument(
        "--smooth", action="store_true", help="v2 smooth steering (frozen settings)"
    )
    k = sub.add_parser("package")
    k.add_argument("--bundle", required=True)
    k.add_argument(
        "--final", required=True, help="output folder of `run` on the final-test tracks"
    )
    k.add_argument("--out", required=True)
    a = p.parse_args(argv)
    random.seed(0)
    (run if a.cmd == "run" else package)(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
