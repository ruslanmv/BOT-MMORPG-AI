"""CarRacing v2 "smooth steering": clean clips, app-player check and play package (dev only).

    PY=.dev-data/sims/venv-metadrive/bin/python
    $PY devtools/play/carracing_smooth_package.py clip --seed 610 --out DIR   # v1.mp4 or v2.mp4: 1280x720, 50 fps, no text,
                                                                               # + events.jsonl (one line per frame)
    $PY devtools/play/carracing_smooth_package.py package --logs DIR... --out PACKAGE_DIR

``clip`` drives with the player the APP uses (games/carracing.py) and, for v2, checks on every frame that it steers
exactly like the tested driver (cr_drive ``student_smooth``). ``package`` takes the verdict from the one-time test
(docs/carracing-v2-visible), never from a later run.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "devtools" / d) for d in ("play", "sim_games")] + [
    str(REPO / "src")
]

import carracing_play as cp  # noqa: E402
import cr_drive as crd  # noqa: E402
from package import build_package  # noqa: E402

V1 = REPO / ".dev-data/play/carracing/package"
V2 = (
    REPO
    / ".dev-data/sims/autoteach-carracing_fine/premium/runs/job_669202633916/bundle"
)
FINAL = REPO / "docs/carracing-v2-visible"
CONTROLLER = {
    "kind": "hybrid",
    "note": "the model steers from the picture, blended and eased like a hand on the wheel; "
    "speed is a simple shared rule (same for all baselines)",
    "smooth_steering": cp.SMOOTH_V2,
}
ACTIONS = [
    {"name": "steer", "low": -1, "high": 1, "from": "model (9 steering classes, blended by confidence, then eased)",
     "steer_classes": dict(crd.FINE_BINS)},
    {"name": "gas", "low": 0, "high": 1, "from": "shared speed rule"},
    {"name": "brake", "low": 0, "high": 1, "from": "shared speed rule"},
]  # fmt: skip


def clip(a) -> None:
    import gymnasium as gym
    import gymnasium.envs.box2d.car_racing as game
    import numpy as np

    from bot_mmorpg.plugins.gameplay.games import carracing as app

    # the filmed picture only: the game's own full drawing size (the AI's 96x96 picture is separate)
    game.VIDEO_W, game.VIDEO_H = game.WINDOW_W, game.WINDOW_H
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    v2 = a.version == "v2"
    folder = V2 if v2 else V1
    manifest = (
        {"action_space": ACTIONS, "controller": CONTROLLER}
        if v2
        else json.loads((V1 / "play_manifest.json").read_text())
    )
    ad = app.CarRacingAdapter(render="rgb_array")
    ad.env.close()
    ad.env = gym.make("CarRacing-v3", render_mode="rgb_array")
    obs = ad.reset(a.seed, "drive")
    drive = app.make_policy(folder, manifest)(ad)
    tested = crd.Student(V2) if v2 else None
    smooth, worst = {"steer": 0.0, **cp.SMOOTH_V2}, 0.0
    w, h = ad.env.render().shape[1::-1]
    enc = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "50",
         "-i", "-", "-vf", "crop=1000:562:0:130,scale=1280:720:flags=lanczos", "-c:v", "libx264", "-crf", "16",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out / f"{a.version}-{a.seed}.mp4")],
        stdin=subprocess.PIPE)  # fmt: skip
    with open(out / f"{a.version}-{a.seed}.events.jsonl", "w") as log:
        while not ad.done:
            act = drive(obs)
            if tested:
                worst = max(
                    worst,
                    abs(act["steer"] - cp.decide(tested, obs.image, smooth)["steer"]),
                )
            ad.step(act)
            enc.stdin.write(np.ascontiguousarray(ad.env.render()).tobytes())
            log.write(json.dumps({"frame": ad.frame - 1, "t": round((ad.frame - 1) / 50, 3), "track": a.seed,
                                  "action": {k: round(v, 4) for k, v in act.items()}, **ad.status()}) + "\n")  # fmt: skip
            obs = ad.observe()
    enc.stdin.close()
    enc.wait()
    print(json.dumps({"version": a.version, "track": a.seed, **ad.status(), "render": [w, h],
                      "largest_difference_from_tested_driver": worst if tested else None}))  # fmt: skip


def package(a) -> None:
    logs = Path(a.out).with_name("logs")
    logs.mkdir(parents=True, exist_ok=True)
    for d in a.logs:
        for f in Path(d).glob("play-events-*.jsonl"):
            (logs / f.name).write_bytes(f.read_bytes())
    s = {
        "student": json.loads((FINAL / "v2/summary-student_smooth.json").read_text()),
        "version_1": json.loads((FINAL / "v1/summary-student.json").read_text()),
        "straight": json.loads((FINAL / "straight/summary-straight.json").read_text()),
    }
    n, v1, st = s["student"], s["version_1"], s["straight"]
    ok = (
        n["mean_progress"] >= max(0.40, st["mean_progress"] + 0.25)
        and n["mean_grass_share"] <= 0.25
        and n["visible_swings_per_100"] <= 0.5 * v1["visible_swings_per_100"]
        and n["mean_abs_dsteer"] <= 0.6 * v1["mean_abs_dsteer"]
        and n["mean_progress"] >= 0.9 * v1["mean_progress"]
    )
    build_package(
        Path(a.out), bundle=V2, game_id="carracing", game="CarRacing-v3 (Gymnasium, MIT)",
        controller_kind="hybrid", controller_note=CONTROLLER["note"],
        metric="track covered in 1000 steps (share of track tiles), higher is better",
        pass_rule="covered >= straight + 0.25 and >= 0.40; grass <= 0.25; visible wobbles <= 0.5 x version 1 and "
                  "steering change per step <= 0.6 x version 1; covered >= 0.9 x version 1 (written before the test)",
        verdict="PASS" if ok else "FAIL",
        results={k: {str(r["seed"]): r["progress"] for r in v["results"]} for k, v in s.items()},
        seeds=[r["seed"] for r in n["results"]], logs_dir=logs,
        observation={"image": "top 84 rows of the 96x96 game picture", "resize_to": "model input size",
                     "input_size": [84, 96]},
        action_space=ACTIONS,
        safety={"max_steps": crd.STEPS, "max_decision_s": 0.5, "frozen_picture_stop": True,
                "controls_released_on_exit": True},
        rerun=".dev-data/sims/venv-metadrive/bin/python devtools/play/carracing_play.py run --bundle <this package> "
              "--smooth --seeds 610 --out out/ --video out/track610.mp4",
        requirements={"python": ">=3.10", "pip": ["gymnasium[box2d]==1.2.0", "torch"]},
        doc="docs/g05-carracing-driving.md",
        extra_evidence={
            "smoothness": {k: {"visible_wobbles_per_100_steps": v["visible_swings_per_100"],
                               "steering_change_per_step": v["mean_abs_dsteer"],
                               "mean_grass_share": v["mean_grass_share"]} for k, v in s.items()},
            "note": "A narrow pass: wobbles 0.49 x version 1, limit 0.50. An earlier, stricter test (tracks 400-409, "
                    "counting tiny corrections too) failed narrowly. The play logs are a repeat of the test tracks "
                    "(mean covered 0.577, the same).",
        },
    )  # fmt: skip
    p = Path(a.out) / "play_manifest.json"
    m = json.loads(p.read_text())
    m["controller"] = CONTROLLER
    m["adapter"] = {"id": "carracing", "code": "devtools/sim_games/cr_drive.py"}
    p.write_text(json.dumps(m, indent=1))
    print(m["evidence"]["verdict"], m["evidence"]["means"])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("clip")
    c.add_argument("--version", choices=("v1", "v2"), default="v2")
    c.add_argument("--seed", type=int, required=True)
    c.add_argument("--out", required=True)
    k = sub.add_parser("package")
    k.add_argument("--logs", nargs="+", required=True)
    k.add_argument("--out", required=True)
    a = ap.parse_args()
    (clip if a.cmd == "clip" else package)(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
