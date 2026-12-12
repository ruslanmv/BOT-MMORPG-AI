"""Run MetaDrive (development-only test world) and record frames with ground truth.

Runs inside the simulator venv made by ``setup.sh metadrive``, under a virtual
screen on headless machines::

    xvfb-run -a -s "-screen 0 1280x720x24" .dev-data/sims/venv-metadrive/bin/python \
        devtools/sim_games/metadrive_run.py frames --steps 300 --every 5 --out .dev-data/sims/runs/md1

Modes
-----
frames  Save every Nth driver's-view frame (PNG) plus ``truth.jsonl`` with what the
        simulator knows: speed, steering, route progress, crashes and whether a
        vehicle is close ahead. Used to score AI labels and Guide answers.
drive   Let a trained AutoTeach model steer on maps it never saw (``--bundle``),
        or a "straight" baseline without it; saves drive_summary.json and drive.gif.
window  Open a visible 1280x720 window and keep driving, so GamePilot's screen or
        window capture can watch a moving game (``--seconds``).

A rule-based driver (MetaDrive's IDM policy) drives; nothing here touches a real
game, a console or an online service.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

CLOSE_M = 12.0  # "car_close": a car this close ahead ...
CLEAR_M = 40.0  # "road_clear": no car this close ahead; in between is "unsure"
NEAR_LANES_M = 5.5  # ... in our lane or the lane next to it (lanes are ~3.5 m wide)
NEARBY_M = 60.0  # cars saved in truth.jsonl, so the rule can be changed later


def _env(args, window: bool, driver: str = "idm"):
    from metadrive.component.sensors.rgb_camera import RGBCamera
    from metadrive.envs.metadrive_env import MetaDriveEnv
    from metadrive.policy.env_input_policy import EnvInputPolicy
    from metadrive.policy.idm_policy import IDMPolicy

    w, h = (int(v) for v in args.size.split("x"))
    cfg = dict(
        use_render=window,
        window_size=(1280, 720),
        # "idm": MetaDrive's rule-based driver (the teacher); "model": our actions
        agent_policy=IDMPolicy if driver == "idm" else EnvInputPolicy,
        num_scenarios=args.scenarios,
        start_seed=args.seed,
        traffic_density=args.traffic,
        map=int(args.map)
        if str(args.map).isdigit()
        else args.map,  # a number: random maps
        log_level=50,
    )
    if getattr(args, "horizon", 0):
        cfg["horizon"] = (
            args.horizon
        )  # end each episode after this many steps (new map)
    if not window:
        cfg.update(
            image_observation=True,
            norm_pixel=False,
            sensors={"rgb_camera": (RGBCamera, w, h)},
            vehicle_config=dict(image_source="rgb_camera"),
        )
    return MetaDriveEnv(cfg)


def _nearby(env):
    """Other vehicles as (metres ahead, metres to the left) relative to our car."""
    me = env.agent
    c, sn = math.cos(me.heading_theta), math.sin(me.heading_theta)
    out = []
    for obj in env.engine.get_objects(lambda o: hasattr(o, "speed_km_h")).values():
        if obj is me:
            continue
        dx, dy = obj.position[0] - me.position[0], obj.position[1] - me.position[1]
        along, across = dx * c + dy * sn, -dx * sn + dy * c
        if math.hypot(along, across) <= NEARBY_M:
            out.append((round(along, 1), round(across, 1)))
    return sorted(out, key=lambda p: math.hypot(*p))


def _truth(env, info, step):
    me = env.agent
    near = _nearby(env)
    ahead = [a for a, x in near if a > 0.0 and abs(x) <= NEAR_LANES_M]
    closest = min(ahead) if ahead else None
    speed = float(me.speed_km_h)
    return {
        "step": step,
        "speed_kmh": round(speed, 1),
        "steering": round(float(me.steering), 3),
        "throttle_brake": round(float(me.throttle_brake), 3),
        "route_completion": round(float(info.get("route_completion", 0.0)), 4),
        "crash": bool(info.get("crash", False)),
        "out_of_road": bool(info.get("out_of_road", False)),
        "closest_ahead_m": closest,
        # A gap between the two labels: 19 m and 21 m look the same in a picture.
        "scene": "car_close"
        if closest is not None and closest <= CLOSE_M
        else ("road_clear" if closest is None or closest > CLEAR_M else "unsure"),
        "moving": speed >= 3.0,
        "nearby": near[:8],
    }


def run_frames(args) -> dict:
    import numpy as np
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    env = _env(args, window=False)
    t0 = time.monotonic()
    obs, info = env.reset()
    saved, episodes, step = 0, 1, 0
    counts: dict = {}
    with open(out / "truth.jsonl", "w") as tf:
        while step < args.steps:
            obs, _r, term, trunc, info = env.step([0.0, 0.0])
            step += 1
            if step % args.every == 0:
                img = obs["image"]
                img = img[..., -1] if img.ndim == 4 else img  # newest stacked frame
                rgb = np.ascontiguousarray(img[..., ::-1]).astype(
                    np.uint8
                )  # BGR -> RGB
                name = f"frame_{saved:05d}.png"
                Image.fromarray(rgb).save(out / name)
                t = _truth(env, info, step)
                t["frame"] = name
                t["episode"] = episodes
                counts[t["scene"]] = counts.get(t["scene"], 0) + 1
                tf.write(json.dumps(t) + "\n")
                saved += 1
            if term or trunc:
                obs, info = env.reset()
                episodes += 1
    env.close()
    summary = {
        "simulator": "metadrive",
        "frames": saved,
        "steps": step,
        "episodes": episodes,
        "scenes": counts,
        "seconds": round(time.monotonic() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def run_window(args) -> dict:
    env = _env(args, window=True)
    env.reset()
    t0, steps = time.monotonic(), 0
    while time.monotonic() - t0 < args.seconds:
        _o, _r, term, trunc, _i = env.step([0.0, 0.0])
        steps += 1
        if term or trunc:
            env.reset()
    env.close()
    return {"simulator": "metadrive", "window_steps": steps, "seconds": args.seconds}


# ---- drive: our model steers ---------------------------------------------------
STEER_BINS = {"left": 0.25, "straight": 0.0, "right": -0.25}
STEER_LOOKAHEAD = 5  # label = mean steering over the next 5 steps (the bend in view)
TARGET_KMH = 25.0


def steer_bin(steering: float) -> str:
    """The teacher's (smoothed) steering as a label (MetaDrive: positive = left)."""
    if steering > 0.05:
        return "left"
    if steering < -0.05:
        return "right"
    return "straight"


def smoothed_steering(rows: list) -> list:
    """Mean steering over the next STEER_LOOKAHEAD steps of the same episode."""
    out = []
    for i, r in enumerate(rows):
        ahead = [
            x["steering"]
            for x in rows[i : i + STEER_LOOKAHEAD]
            if x.get("episode") == r.get("episode")
        ]
        out.append(sum(ahead) / len(ahead))
    return out


def _speed_keeper(speed_kmh: float) -> float:
    return 0.5 if speed_kmh < TARGET_KMH else 0.0


def run_drive(args) -> dict:
    """Let a trained model (or a 'straight' baseline) steer on unseen maps."""
    import sys

    import numpy as np
    from PIL import Image

    model = man = None
    if args.bundle:
        repo = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(repo / "src"))
        import torch

        from bot_mmorpg.plugins.ai_training import export as ex

        model, man = ex.load_bundle(Path(args.bundle))
        h, w = man["preprocessing"]["input_shape"][:2]
        classes = man["label_schema"]["classes"]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    env = _env(args, window=False, driver="model")
    results, gif = [], []
    t0 = time.monotonic()
    for ep in range(args.episodes):
        obs, info = env.reset(seed=args.seed + ep)
        steps, ended = 0, "time limit"
        for steps in range(1, args.steps + 1):
            img = obs["image"]
            img = img[..., -1] if img.ndim == 4 else img
            rgb = np.ascontiguousarray(img[..., ::-1]).astype(np.uint8)
            if model is not None:
                x = np.asarray(Image.fromarray(rgb).resize((w, h)), np.float32) / 255.0
                with torch.no_grad():
                    k = int(model(torch.from_numpy(x).permute(2, 0, 1)[None]).argmax(1))
                steer = STEER_BINS[classes[k]]
            else:
                steer = 0.0
            obs, _r, term, trunc, info = env.step(
                [steer, _speed_keeper(env.agent.speed_km_h)]
            )
            if ep == 0 and steps % 3 == 0 and len(gif) < 120:
                gif.append(Image.fromarray(rgb))
            if term or trunc:
                ended = (
                    "arrived"
                    if info.get("arrive_dest")
                    else "off the road"
                    if info.get("out_of_road")
                    else "crash"
                    if info.get("crash")
                    else "stopped"
                )
                break
        results.append(
            {
                "seed": args.seed + ep,
                "steps": steps,
                "ended": ended,
                "route_completion": round(float(info.get("route_completion", 0.0)), 4),
            }
        )
    env.close()
    if gif:
        gif[0].save(
            out / "drive.gif",
            save_all=True,
            append_images=gif[1:],
            duration=100,
            loop=0,
        )
    rc = [r["route_completion"] for r in results]
    summary = {
        "simulator": "metadrive",
        "driver": "model" if model is not None else "straight baseline",
        "model_id": man["model_id"] if man else None,
        "episodes": results,
        "mean_route_completion": round(sum(rc) / len(rc), 4),
        "arrived": sum(r["ended"] == "arrived" for r in results),
        "seconds": round(time.monotonic() - t0, 1),
    }
    (out / "drive_summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames", "window", "drive"])
    p.add_argument("--steps", type=int, default=300)
    p.add_argument("--every", type=int, default=5)
    p.add_argument("--seconds", type=float, default=60.0)
    p.add_argument("--out", default=".dev-data/sims/runs/metadrive")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--scenarios", type=int, default=10)
    p.add_argument("--traffic", type=float, default=0.2)
    p.add_argument(
        "--map",
        default="SCrRX",
        help="MetaDrive block string (S straight, C curve, r ramp, R roundabout, X intersection)",
    )
    p.add_argument("--size", default="320x180")
    p.add_argument(
        "--bundle",
        help="drive mode: AutoTeach model folder (omit for the straight baseline)",
    )
    p.add_argument("--episodes", type=int, default=5)
    p.add_argument(
        "--horizon",
        type=int,
        default=0,
        help="steps per episode before a new map (0: until the route ends)",
    )
    args = p.parse_args(argv)
    runners = {"frames": run_frames, "window": run_window, "drive": run_drive}
    res = runners[args.mode](args)
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
