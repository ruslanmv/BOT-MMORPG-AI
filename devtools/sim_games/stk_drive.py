"""SuperTuxKart closed-loop driving (G02): record a teacher, evaluate controllers on real laps.

Development only, offline, through the game's own Python API (pystk2, SuperTuxKart 1.5).
Our kart is PLAYER_CONTROL: every action comes from the controller named below, and the
action source is written to the trace.

Controllers
  straight  full throttle, wheel centred (simple baseline)
  pursuit   classical pure pursuit on the track's centre line (reads track state; the
            TEACHER for data and a reference, never presented as the learned driver)
  student   a vision-only AutoTeach bundle: one 224x126 picture -> steering bin
            (inputs: the rendered picture only; throttle fixed at full)

    # record teacher data with corrective perturbations (DAgger-lite)
    python devtools/sim_games/stk_drive.py record --tracks black_forest,hacienda --out RUN
    # closed-loop evaluation on unseen tracks
    python devtools/sim_games/stk_drive.py eval --controller pursuit --tracks cocoa_temple --out EVAL
    python devtools/sim_games/stk_drive.py eval --controller student --bundle B --tracks ... --out EVAL

Episode metrics: lap finished, lap time, best progress along the track (fraction of a
lap), rescues used, share of steps off the road, mean controller latency. Every step's
action, source and kart state are written to action-trace.jsonl.

Run under Xvfb (24-bit), e.g. xvfb-run -a -s "-screen 0 1024x768x24".
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

W, H = 224, 126  # render size = the student's input size
STEER_BINS = {
    "hard_left": -1.0,
    "left": -0.45,
    "straight": 0.0,
    "right": 0.45,
    "hard_right": 1.0,
}
BIN_NAMES = list(STEER_BINS)
# pystk2 world: x/z plane; with this sign a positive cross product means "target is to the
# left", which needs a NEGATIVE steer value in SuperTuxKart (checked by driving full laps).
STEER_SIGN = -1.0
MAX_NODE_JUMP = (
    4  # segments the kart may advance in one step and still count as progress
)


def steer_bin(steer: float) -> str:
    """Nearest bin for a continuous teacher steer value (-1..1)."""
    return min(STEER_BINS, key=lambda b: abs(STEER_BINS[b] - steer))


def pursuit_steer(loc, front, target, gain: float = 2.0) -> float:
    """Pure pursuit on the x/z plane: steer toward `target` (clipped to -1..1)."""
    fx, fz = front[0] - loc[0], front[2] - loc[2]
    tx, tz = target[0] - loc[0], target[2] - loc[2]
    cross = fx * tz - fz * tx
    dot = fx * tx + fz * tz
    ang = math.atan2(cross, dot)
    return max(-1.0, min(1.0, STEER_SIGN * gain * ang))


def lookahead_point(nodes, dists, length: float, d: float, ahead: float):
    """The centre-line point `ahead` metres past distance `d` (wrapping the lap)."""
    want = (d + ahead) % length
    for (a, b), (da, db) in zip(nodes, dists):
        if da <= want <= db and db > da:
            f = (want - da) / (db - da)
            return [a[i] + f * (b[i] - a[i]) for i in range(3)]
    return list(nodes[0][1])


class Student:
    def __init__(self, bundle: str):
        import torch  # noqa: F401

        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
        from bot_mmorpg.plugins.ai_training import export as ex

        self.model, man = ex.load_bundle(Path(bundle))
        self.model.eval()
        self.classes = man["label_schema"]["classes"]
        self.h, self.w = man["preprocessing"]["input_shape"][:2]

        with torch.no_grad():  # warm up once, so the first real decision is not slow
            self.model(torch.zeros(1, 3, self.h, self.w))

    def __call__(self, image) -> float:
        import numpy as np
        import torch
        from PIL import Image

        im = Image.fromarray(np.asarray(image)).convert("RGB").resize((self.w, self.h))
        x = (
            torch.from_numpy(np.asarray(im, np.uint8)[None])
            .permute(0, 3, 1, 2)
            .float()
            .div(255)
        )
        with torch.no_grad():
            c = self.classes[int(self.model(x).argmax(1))]
        return STEER_BINS[c]


def run_episode(track, controller, *, seed, max_steps, out=None, record=False, perturb=0.0, rng=None,
                student=None, trace=None, frame_every=3, ep=0, counter=None, beta=1.0,
                speed_target=None, rescue_on=True, stuck_steps=150, record_from=40):  # fmt: skip
    import numpy as np
    import pystk2
    from PIL import Image

    rc = pystk2.RaceConfig(track=track, num_kart=1, laps=1, seed=seed)
    rc.players[0].controller = pystk2.PlayerConfig.Controller.PLAYER_CONTROL
    race = pystk2.Race(rc)
    race.start()
    tr = pystk2.Track()
    tr.update()
    nodes, dists, length = tr.path_nodes, tr.path_distance, float(tr.length)
    st = pystk2.WorldState()
    a = pystk2.Action()
    best, off, rescues, slow, lat, push, confirmed = 0.0, 0, 0, 0, [], 0, 0
    last_gain, stuck = 0, False
    finished, lap_time, steps = False, None, 0
    rows = []
    for step in range(max_steps):
        st.update()
        k = st.karts[0]
        d = float(k.distance_down_track)
        # Honest progress: the kart must reach the track's segments IN ORDER (at most a few
        # ahead at a time). Start-line offsets, shortcuts, wrong-way laps and rescue jumps
        # never count. distance_down_track / overall_distance both over-reported this.
        node = int(k.node)
        if 0 < node - confirmed <= MAX_NODE_JUMP:
            confirmed, last_gain = node, step
        best = max(best, float(dists[confirmed][1]) / length if confirmed else 0.0)
        teacher = pursuit_steer(
            k.location, k.front, lookahead_point(nodes, dists, length, d, 12.0)
        )
        t0 = time.perf_counter()
        if controller == "straight":
            steer = 0.0
        elif controller == "pursuit":
            steer = teacher
        else:
            steer = student(race.render_data[0].image)
        lat.append((time.perf_counter() - t0) * 1000)
        source = controller
        if (
            record and student is not None and rng is not None
        ):  # DAgger: student drives part
            if rng.random() >= beta:  # of the time; every label is still the teacher's
                steer, source = student(race.render_data[0].image), "student"
        if record and rng is not None:  # corrective data: perturb, but label = teacher
            if push > 0:
                steer, push, source = rng.choice([-1.0, 1.0]), push - 1, "perturbation"
            elif rng.random() < perturb:
                push = rng.randint(4, 12)
        speed = float(np.linalg.norm(k.velocity))
        # G02b: one shared speed rule (every driver, teacher too) so only steering differs;
        # None keeps the original full throttle of the first attempt
        accel, brake = (
            (1.0, False)
            if speed_target is None
            else ((1.0 if speed < speed_target else 0.0), speed > speed_target + 4)
        )
        a.acceleration, a.steer, a.brake, a.drift, a.nitro = (
            accel,
            float(steer),
            brake,
            False,
            False,
        )
        slow = slow + 1 if (step > 60 and speed < 1.0) else 0
        a.rescue = (
            rescue_on and slow > 40
        )  # stuck for ~3 s: the in-game rescue (counted)
        if a.rescue:
            rescues, slow = rescues + 1, 0
        off += 0 if k.is_on_road else 1
        if (
            record
            and step > record_from
            and step % frame_every == 0
            and source != "perturbation"
        ):
            name = f"frame_{counter[0]:05d}.jpg"
            Image.fromarray(np.asarray(race.render_data[0].image)).save(
                out / name, quality=90
            )
            rows.append({"frame": name, "episode": ep, "track": track, "step": step,
                         "teacher_steer": round(teacher, 3), "scene": steer_bin(teacher),
                         "on_road": bool(k.is_on_road), "progress": round(d / length, 4)})  # fmt: skip
            counter[0] += 1
        if trace is not None:
            trace.write(json.dumps({"ep": ep, "track": track, "step": step, "source": source,
                                    "steer": round(float(steer), 3), "accel": 1.0, "rescue": bool(a.rescue),
                                    "progress": round(d / length, 4), "on_road": bool(k.is_on_road),
                                    "speed": round(speed, 2)}) + "\n")  # fmt: skip
        race.step(a)
        steps = step + 1
        if int(k.finished_laps) >= 1 or k.has_finished_race:
            finished, lap_time = True, round(float(st.time), 1)
            break
        if not rescue_on and step - last_gain > stuck_steps and step > 60:
            stuck = True  # no new progress for stuck_steps: the run ends (no rescue)
            break
    race.stop()
    del race
    return {
        "track": track,
        "controller": controller,
        "seed": seed,
        "finished_lap": finished,
        "lap_time_s": lap_time,
        "best_progress": round(1.0 if finished else best, 3),
        "rescues": rescues,
        "off_road_share": round(off / max(1, steps), 3),
        "steps": steps,
        "stuck": stuck,
        "ms_per_decision": round(sum(lat) / max(1, len(lat)), 2),
    }, rows


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("record", "eval"):
        q = sub.add_parser(name)
        q.add_argument("--tracks", required=True)
        q.add_argument("--seed", type=int, default=1)
        q.add_argument("--episodes", type=int, default=1, help="per track")
        q.add_argument("--max-steps", type=int, default=3000)
        q.add_argument("--out", required=True)
    rec, ev = sub.choices["record"], sub.choices["eval"]
    for q in (sub.choices["record"], sub.choices["eval"]):
        q.add_argument(
            "--speed-target",
            type=float,
            help="shared speed rule (m/s); default full throttle",
        )
        q.add_argument(
            "--no-rescue", action="store_true", help="no in-game rescue; end when stuck"
        )
    rec.add_argument(
        "--perturb", type=float, default=0.03, help="chance per step to start a push"
    )
    rec.add_argument("--frame-every", type=int, default=3)
    rec.add_argument(
        "--record-from",
        type=int,
        default=40,
        help="first step saved (5 = include the countdown)",
    )
    rec.add_argument("--bundle", help="DAgger: a student that drives part of the time")
    rec.add_argument(
        "--beta",
        type=float,
        default=0.5,
        help="DAgger: share of steps the teacher drives",
    )
    ev.add_argument(
        "--controller", choices=["straight", "pursuit", "student"], required=True
    )
    ev.add_argument("--bundle")
    a = p.parse_args(argv)

    import pystk2

    cfg = pystk2.GraphicsConfig.hd()
    cfg.screen_width, cfg.screen_height = W, H
    pystk2.init(cfg)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)
    want_student = getattr(a, "controller", "") == "student" or (
        a.cmd == "record" and a.bundle
    )
    student = Student(a.bundle) if want_student else None
    results, counter = [], [0]
    truth = open(out / "truth.jsonl", "w") if a.cmd == "record" else None
    with open(out / "action-trace.jsonl", "w") as trace:
        ep = 0
        for track in [t for t in a.tracks.split(",") if t]:
            for i in range(a.episodes):
                seed = a.seed * 1000 + ep
                try:
                    res, rows = run_episode(
                        track, "pursuit" if a.cmd == "record" else a.controller, seed=seed,
                        max_steps=a.max_steps, out=out, record=a.cmd == "record",
                        perturb=getattr(a, "perturb", 0.0), rng=rng, student=student, trace=trace,
                        frame_every=getattr(a, "frame_every", 3), ep=ep, counter=counter,
                        beta=getattr(a, "beta", 1.0), speed_target=a.speed_target,
                        rescue_on=not a.no_rescue, record_from=getattr(a, "record_from", 40),
                    )  # fmt: skip
                except Exception as e:  # noqa: BLE001 -- some tracks crash the game
                    res, rows = (
                        {"track": track, "error": str(e)[:200], "seed": seed},
                        [],
                    )
                results.append(res)
                print(json.dumps(res), flush=True)
                for r in rows:
                    truth.write(json.dumps(r) + "\n")
                ep += 1
    if truth:
        truth.close()
    ok = [r for r in results if "error" not in r]
    summary = {
        "mode": a.cmd,
        "controller": "pursuit (teacher)" if a.cmd == "record" else a.controller,
        "bundle": getattr(a, "bundle", None),
        "episodes": len(results),
        "laps_finished": sum(r["finished_lap"] for r in ok),
        "mean_best_progress": round(
            sum(r["best_progress"] for r in ok) / max(1, len(ok)), 3
        ),
        "rescues": sum(r["rescues"] for r in ok),
        "frames": counter[0],
        "results": results,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
