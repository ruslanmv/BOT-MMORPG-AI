"""MetaDrive Pilot: the Kart Pilot recipe on MetaDrive (dev only; play factory, game #2 of the recipe).

Same model as SuperTuxKart (`bot_mmorpg.plugins.gameplay.kart_pilot`): the camera picture (last 4 frames) + a 64x64
minimap (MetaDrive's own top-down view, heading up) -> steering in 7 bins; speed follows a shared rule. Teacher:
MetaDrive's IDM driver (reads the road network; it only labels). Recording injects small mistakes (DART) so recovery
is in the data. Driving tests: no help, a run ends at the destination, off the road, a crash or the step limit.

    xvfb-run -a -s "-screen 0 640x480x24" .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/md_pilot.py \
        record --seeds 0-19 --out RUN
    .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/md_pilot.py train --runs RUN --out PILOT
    xvfb-run ... md_pilot.py drive --seeds 1000-1009 --controller pilot|straight|random|teacher --bundle PILOT --out OUT
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from bot_mmorpg.plugins.gameplay import kart_pilot as kp  # noqa: E402

TARGET_KMH = 30.0
MAP_BLOCKS = 3
HORIZON = 700


def parse_seeds(text: str):
    out = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


def make_env(seed: int, traffic: float, recording: bool = False):
    from metadrive.component.sensors.rgb_camera import RGBCamera
    from metadrive.envs import MetaDriveEnv

    return MetaDriveEnv(dict(
        use_render=False, num_scenarios=1, start_seed=seed, traffic_density=traffic, map=MAP_BLOCKS, horizon=HORIZON,
        log_level=50, image_observation=True, norm_pixel=False, stack_size=1,
        sensors={"rgb_camera": (RGBCamera, kp.VIEW_W, kp.VIEW_H)}, vehicle_config=dict(image_source="rgb_camera"),
        # recording only: keep going after a line touch / leaving the road so the teacher shows the recovery;
        # tests use MetaDrive's strict defaults (every one of those ends the run)
        **(dict(out_of_road_done=False, on_continuous_line_done=False, crash_vehicle_done=False, crash_object_done=False)
           if recording else {}),
    ))  # fmt: skip


def minimap(env):
    """MetaDrive's top-down view around the car, heading up, as a 64x64 RGB minimap."""
    from PIL import Image

    td = env.render(mode="topdown", window=False, screen_size=(160, 160), target_agent_heading_up=True,
                    scaling=2.4, film_size=(400, 400))  # fmt: skip
    return np.asarray(
        Image.fromarray(np.asarray(td, np.uint8)).resize((kp.MAP, kp.MAP))
    )


def speed_rule(kmh: float) -> float:
    target = float(
        os.environ.get("MD_TARGET_KMH", TARGET_KMH)
    )  # same rule for every driver (pilot, teacher, baselines)
    return 0.5 if kmh < target else (0.0 if kmh < target + 8 else -0.3)


def episode(
    seed,
    controller,
    *,
    traffic,
    pilot=None,
    encoder=None,
    rng=None,
    dart=0.0,
    record=None,
    frames_out=None,
    beta=1.0,
):
    import torch
    from metadrive.policy.idm_policy import IDMPolicy

    env = make_env(seed, traffic, recording=record is not None)
    obs, info = env.reset(seed=seed)
    teacher = IDMPolicy(env.agent, seed)
    rnd = rng or random.Random(seed)
    feats, push, push_dir, steps, ended, lat = [], 0, 0.0, 0, "time limit", []
    for steps in range(1, HORIZON + 1):
        img = obs["image"]
        img = img[..., -1] if img.ndim == 4 else img
        rgb = np.ascontiguousarray(img[..., ::-1]).astype(
            np.uint8
        )  # MetaDrive camera is BGR
        try:
            t_steer = float(np.clip(teacher.act(env.agent.id)[0], -1, 1))
        except Exception:  # noqa: BLE001 -- the teacher can fail at map edges; label straight then
            t_steer = 0.0
        need = controller == "pilot" or record is not None or pilot is not None
        if need:
            mmap = minimap(env)
            views, maps = kp.to_tensors([rgb], mmap)
            with torch.no_grad():
                feats.append(encoder.features(views)[0, 0])
            del feats[: -kp.FRAMES]
            window = [feats[0]] * (kp.FRAMES - len(feats)) + feats
        t0 = time.perf_counter()
        if controller == "teacher" and pilot is not None and rnd.random() >= beta:
            # DAgger: the pilot drives this step; the teacher's label is still what gets recorded
            with torch.no_grad():
                steer = kp.STEER_BINS[
                    int(
                        pilot.forward_features(torch.stack(window)[None], maps).argmax(
                            1
                        )
                    )
                ]
        elif controller == "teacher":
            steer = t_steer
        elif controller == "straight":
            steer = 0.0
        elif controller == "random":
            steer = rnd.choice(kp.STEER_BINS)
        else:
            with torch.no_grad():
                steer = kp.STEER_BINS[
                    int(
                        pilot.forward_features(torch.stack(window)[None], maps).argmax(
                            1
                        )
                    )
                ]
        lat.append((time.perf_counter() - t0) * 1000)
        source = controller
        if (
            record is not None and dart > 0
        ):  # DART: small injected mistakes, labelled with the teacher's correction
            if push > 0:
                steer, push, source = push_dir, push - 1, "mistake"
            elif rnd.random() < dart:
                push, push_dir = (
                    rnd.randint(2, 5),
                    rnd.choice([-0.3, -0.15, 0.15, 0.3]),
                )  # milder than karts
        if record is not None:
            record.append({"feat": feats[-1].to(torch.float16).numpy(), "map": mmap, "label": kp.steer_bin(t_steer),
                           "source": source})  # fmt: skip
        if frames_out is not None:
            frames_out.append(rgb)
        obs, _r, term, trunc, info = env.step([steer, speed_rule(env.agent.speed_km_h)])
        if term or trunc:
            ended = ("arrived" if info.get("arrive_dest") else "off the road" if info.get("out_of_road")
                     else "crash" if info.get("crash") else "time limit")  # fmt: skip
            break
    rc = float(info.get("route_completion", 0.0))
    env.close()
    return {"seed": seed, "controller": controller, "ended": ended, "arrived": ended == "arrived",
            "route_completion": round(rc, 4), "steps": steps, "ms_per_decision": round(sum(lat) / max(1, len(lat)), 2)}  # fmt: skip


def cmd_record(a):
    pilot = None
    if a.bundle:  # DAgger round: the pilot drives part of the time (its frozen encoder also makes the features)
        pilot, _ = kp.load(Path(a.bundle))
    enc = pilot if pilot is not None else kp.build_model(pretrained=True).eval()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng, n = random.Random(a.base_seed), 0
    for seed in parse_seeds(a.seeds):
        rows: list = []
        try:
            res = episode(
                seed,
                "teacher",
                traffic=a.traffic,
                encoder=enc,
                rng=rng,
                dart=a.dart,
                record=rows,
                pilot=pilot,
                beta=a.beta,
            )
        except Exception as e:  # noqa: BLE001
            res = {"seed": seed, "error": str(e)[:200]}
        if rows:
            np.savez_compressed(out / f"md-{seed}.npz", feat=np.stack([r["feat"] for r in rows]),
                                map=np.stack([r["map"] for r in rows]), label=np.array([r["label"] for r in rows], np.int8),
                                mistake=np.array([r["source"] == "mistake" for r in rows]))  # fmt: skip
            n += len(rows)
        print(json.dumps(res), flush=True)
    (out / "summary.json").write_text(
        json.dumps(
            {
                "mode": "record",
                "steps": n,
                "dart": a.dart,
                "traffic": a.traffic,
                "dagger_bundle": a.bundle,
                "beta": a.beta,
            },
            indent=1,
        )
    )


def cmd_drive(a):
    pilot = None
    if a.controller == "pilot":
        pilot, _ = kp.load(Path(a.bundle))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for i, seed in enumerate(parse_seeds(a.seeds)):
        try:
            r = episode(
                seed,
                a.controller,
                traffic=a.traffic,
                pilot=pilot,
                encoder=pilot,
                rng=random.Random(seed),
            )
        except Exception as e:  # noqa: BLE001
            r = {"seed": seed, "error": str(e)[:200]}
        res.append(r)
        print(json.dumps(r), flush=True)
    ok = [r for r in res if "error" not in r]
    summ = {"controller": a.controller, "bundle": a.bundle, "episodes": len(res),
            "arrived": sum(r["arrived"] for r in ok),
            "mean_route_completion": round(sum(r["route_completion"] for r in ok) / max(1, len(ok)), 4), "results": res}  # fmt: skip
    (out / f"summary-{a.controller}.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({k: v for k, v in summ.items() if k != "results"}))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--seeds", required=True)
    r.add_argument("--base-seed", type=int, default=1)
    r.add_argument("--dart", type=float, default=0.03)
    r.add_argument("--traffic", type=float, default=0.1)
    r.add_argument("--bundle", help="DAgger: the pilot drives part of the time")
    r.add_argument(
        "--beta",
        type=float,
        default=0.5,
        help="DAgger: share of steps the teacher drives",
    )
    r.add_argument("--out", required=True)
    d = sub.add_parser("drive")
    d.add_argument("--seeds", required=True)
    d.add_argument(
        "--controller",
        choices=["pilot", "straight", "random", "teacher"],
        required=True,
    )
    d.add_argument("--bundle")
    d.add_argument("--traffic", type=float, default=0.1)
    d.add_argument("--out", required=True)
    t = sub.add_parser(
        "train"
    )  # same trainer as SuperTuxKart (the recorded files have the same layout)
    t.add_argument("--runs", required=True)
    t.add_argument("--epochs", type=int, default=12)
    t.add_argument("--out", required=True)
    a = p.parse_args(argv)
    if a.cmd == "train":
        import stk_pilot

        return (
            stk_pilot.main(
                [
                    "train",
                    "--runs",
                    a.runs,
                    "--epochs",
                    str(a.epochs),
                    "--augment",
                    "--out",
                    a.out,
                ]
            )
            or 0
        )
    {"record": cmd_record, "drive": cmd_drive}[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
