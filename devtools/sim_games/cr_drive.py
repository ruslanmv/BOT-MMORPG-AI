"""G05 CarRacing: can a model drive from the picture alone? (development only)

CarRacing (Gymnasium, MIT) runs through the G04 safe controller
(``bot_mmorpg.plugins.gameplay``): actions are clamped, a slow decision or frozen picture
stops the run, controls are released on every exit and each step is recorded with its
action source. Evaluator truth (track tiles) never reaches the student.

Drivers (the same simple speed rule for all but the teacher, so only steering differs):

* ``teacher``  -- the recorder's track-following driver (reads the track: privileged)
* ``student``  -- learned steering from the 96x84 picture (hybrid: rule-based speed)
* ``straight`` -- steering 0
* ``random``   -- a new random steering every 10 steps

Score per track: share of track tiles covered in 1000 steps (20 s of game time), lap
finished, and the share of steps with all four wheels on grass.

    PY=.dev-data/sims/venv-metadrive/bin/python
    $PY devtools/sim_games/cr_drive.py record --seeds 100-139 --out .dev-data/sims/runs/crd-train
    $PY devtools/sim_games/cr_drive.py eval --controller student --bundle B --seeds 200-204
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from bot_mmorpg.plugins.gameplay import adapter as gp  # noqa: E402

STEPS = 1000
SKIP = 50  # the camera zooms in during the first steps
TARGET_KMH = float(
    os.environ.get("CR_TARGET_KMH", "30")
)  # the shared speed rule (CarRacing speed units); harder tests raise it
STEER_BINS = {
    "hard_left": -0.8,
    "left": -0.35,
    "straight": 0.0,
    "right": 0.35,
    "hard_right": 0.8,
}


# v2: 9 finer steering positions (smaller jumps, and blended by confidence at play time)
FINE_BINS = {
    "hard_left": -0.8, "left": -0.5, "mid_left": -0.3, "slight_left": -0.12, "straight": 0.0,
    "slight_right": 0.12, "mid_right": 0.3, "right": 0.5, "hard_right": 0.8,
}  # fmt: skip


def fine_bin(s: float) -> str:
    return min(FINE_BINS, key=lambda k: abs(FINE_BINS[k] - s))


def bins_for(classes) -> dict:
    """The steering value of each class: 9 classes = FINE_BINS, else the original 5 (v1 unchanged)."""
    return FINE_BINS if len(classes) == len(FINE_BINS) else STEER_BINS


def steer_bin(s: float) -> str:
    if s <= -0.55:
        return "hard_left"
    if s <= -0.15:
        return "left"
    if s < 0.15:
        return "straight"
    if s < 0.55:
        return "right"
    return "hard_right"


def speed_rule(speed: float) -> Dict[str, float]:
    """The same simple speed hold for every non-teacher driver."""
    return {
        "gas": 0.5 if speed < TARGET_KMH else 0.0,
        "brake": 0.4 if speed > TARGET_KMH + 8 else 0.0,
    }


def parse_seeds(text: str) -> List[int]:
    out: List[int] = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


class CarRacingAdapter(gp.GameAdapter):
    game_id = "carracing"

    def __init__(self) -> None:
        super().__init__()
        import gymnasium as gym

        import carracing_run as cr

        self.cr = cr
        self.env = gym.make("CarRacing-v3", render_mode="rgb_array")
        self.frame = 0
        self.done = False
        self.video: Optional[list] = None  # set to [] to keep every rendered frame

    def reset(self, seed: int, challenge: str) -> gp.Observation:
        import numpy as np

        self.obs, _ = self.env.reset(seed=seed)
        self.i, self.frame, self.done, self.grass, self.steps = 0, 0, False, 0, 0
        for _ in range(SKIP):
            self.obs, *_ = self.env.step(np.zeros(3, dtype=np.float32))
        return self.observe()

    def observe(self) -> gp.Observation:
        h = self.env.unwrapped.car.hull
        return gp.Observation(self.frame, time.monotonic(), self.obs[:84],
                              {"speed": math.hypot(*h.linearVelocity)})  # fmt: skip

    def allowed_actions(self) -> List[gp.ActionSpec]:
        return [gp.ActionSpec("steer", -1, 1), gp.ActionSpec("gas", 0, 1),
                gp.ActionSpec("brake", 0, 1)]  # fmt: skip

    def step(self, action: Dict[str, float]) -> None:
        import numpy as np

        if self.done:
            return
        u = self.env.unwrapped
        a = np.array(
            [action["steer"], action["gas"], action["brake"]], dtype=np.float32
        )
        self.obs, _r, term, trunc, _ = self.env.step(a)
        if self.video is not None:
            self.video.append(self.env.render())
        self.frame += 1
        self.steps += 1
        h = u.car.hull
        self.i = self.cr._nearest(u.track, h.position[0], h.position[1], self.i)
        if all(len(w.tiles) == 0 for w in u.car.wheels):
            self.grass += 1
        self.done = bool(term or trunc) or self.steps >= STEPS

    def status(self) -> Dict[str, Any]:
        u = self.env.unwrapped
        n = len(u.track)
        return {"done": self.done, "progress": round(u.tile_visited_count / n, 4),
                "lap": bool(u.tile_visited_count >= n), "steps": self.steps,
                "grass_share": round(self.grass / max(1, self.steps), 4)}  # fmt: skip

    def evaluator_truth(self) -> Dict[str, Any]:
        return {"tile": self.i, "tiles": len(self.env.unwrapped.track)}

    def stop(self) -> None:
        pass  # the env is reused between tracks; close() ends it


# ----------------------------------------------------------------------- drivers


def teacher(ad: CarRacingAdapter, rnd: random.Random) -> Dict[str, float]:
    u = ad.env.unwrapped
    s, g, b = ad.cr.drive(u, ad.i, rnd)
    return {"steer": s, "gas": g, "brake": b}


# v2 "smooth teacher" (additive; carracing_run.drive stays as it is for the older models): aims further ahead with a
# gentler gain, no random noise on every step, and eases its hands, so the student learns calm steering.
SMOOTH_TEACHER = {"ahead": int(os.environ.get("CR_T_AHEAD", "8")), "gain": float(os.environ.get("CR_T_GAIN", "1.6")),
                  "ease": float(os.environ.get("CR_T_EASE", "0.6"))}  # fmt: skip


def smooth_teacher_steer(ad: "CarRacingAdapter", state: dict) -> float:
    u = ad.env.unwrapped
    tr, hull = u.track, u.car.hull
    tx, ty = tr[(ad.i + SMOOTH_TEACHER["ahead"]) % len(tr)][2:4]
    f = hull.GetWorldVector((0, 1))
    dx, dy = tx - hull.position[0], ty - hull.position[1]
    ang = math.atan2(f[0] * dy - f[1] * dx, f[0] * dx + f[1] * dy)
    target = max(-1.0, min(1.0, -SMOOTH_TEACHER["gain"] * ang))
    e = SMOOTH_TEACHER["ease"]
    state["t_steer"] = e * state.get("t_steer", 0.0) + (1 - e) * target
    return state["t_steer"]


class Student:
    def __init__(self, bundle: Path) -> None:
        import torch

        from bot_mmorpg.plugins.ai_training import export as ex

        self.torch = torch
        self.model, man = ex.load_bundle(bundle)
        self.model.eval()
        self.classes = man["label_schema"]["classes"]
        self.bins = bins_for(self.classes)
        self.h, self.w = man["preprocessing"]["input_shape"][:2]
        with torch.no_grad():  # warm up once, so the first real decision is not slow
            self.model(torch.zeros(1, 3, self.h, self.w))

    def steer(self, image) -> float:
        from PIL import Image
        import numpy as np

        x = np.asarray(
            Image.fromarray(np.ascontiguousarray(image)).resize((self.w, self.h))
        )
        with self.torch.no_grad():
            t = (
                self.torch.from_numpy(x.copy()[None])
                .permute(0, 3, 1, 2)
                .float()
                .div(255)
            )
            return self.bins[self.classes[int(self.model(t)[0].argmax())]]

    def steer_expected(self, image) -> float:
        """v2: the steering classes blended by the model's confidence (no snapping to one of 5 positions)."""
        from PIL import Image
        import numpy as np

        x = np.asarray(
            Image.fromarray(np.ascontiguousarray(image)).resize((self.w, self.h))
        )
        with self.torch.no_grad():
            t = (
                self.torch.from_numpy(x.copy()[None])
                .permute(0, 3, 1, 2)
                .float()
                .div(255)
            )
            p = self.torch.softmax(self.model(t)[0], 0).tolist()
        return float(sum(pi * self.bins[c] for pi, c in zip(p, self.classes)))


# v2 "smooth hands": blended steering, eased (EMA) and limited per step like a person's hands (50 steps/s)
SMOOTH_ALPHA = float(
    os.environ.get("CR_SMOOTH_ALPHA", "0.5")
)  # weight of the previous steering
SMOOTH_MAX_STEP = float(
    os.environ.get("CR_SMOOTH_MAX_STEP", "0.08")
)  # most the wheel turns per step


SMOOTH_DEADBAND = float(
    os.environ.get("CR_SMOOTH_DEADBAND", "0")
)  # ignore target changes smaller than this


def smooth_steer(
    prev: float,
    target: float,
    alpha: float = None,
    max_step: float = None,
    deadband: float = None,
) -> float:
    a = SMOOTH_ALPHA if alpha is None else alpha
    m = SMOOTH_MAX_STEP if max_step is None else max_step
    db = SMOOTH_DEADBAND if deadband is None else deadband
    if (
        abs(target - prev) < db
    ):  # a tiny correction: keep the wheel where it is (no left-right dithering)
        return prev
    want = a * prev + (1 - a) * target
    return max(prev - m, min(prev + m, want))


VISIBLE_SWING = 0.10  # a tenth of the wheel's travel to one side: what a viewer can see


def visible_swings(steers: list, size: float = VISIBLE_SWING) -> int:
    """How often the wheel turns back by at least ``size``, however many steps the swing takes.

    Counting big single steps misses slow wide swings, and v2's wheel is capped at 0.05 a step.
    """
    if not steers:
        return 0
    low = high = steers[0]
    way, turns = 0, 0
    for x in steers[1:]:
        low, high = min(low, x), max(high, x)
        if way >= 0 and high - x >= size:
            turns += way > 0
            way, low = -1, x
        elif way <= 0 and x - low >= size:
            turns += way < 0
            way, high = 1, x
    return turns


def wobble(steers: list) -> dict:
    """How wobbly the steering was: mean |change| per step and direction flips per 100 steps."""
    d = [b - a for a, b in zip(steers, steers[1:])]
    moves = [
        x for x in d if abs(x) > 0.02
    ]  # real wheel movements (holding still is skipped)
    flips = sum(
        1 for x, y in zip(moves, moves[1:]) if (x > 0) != (y > 0)
    )  # left<->right reversals
    big = [
        x for x in d if abs(x) >= 0.05
    ]  # moves big enough to see in the video (report only)
    big_flips = sum(1 for x, y in zip(big, big[1:]) if (x > 0) != (y > 0))
    return {"mean_abs_dsteer": round(sum(abs(x) for x in d) / max(1, len(d)), 4),
            "flips_per_100": round(100 * flips / max(1, len(d)), 2),
            "visible_flips_per_100": round(100 * big_flips / max(1, len(d)), 2),
            "visible_swings_per_100": round(100 * visible_swings(steers) / max(1, len(d)), 2)}  # fmt: skip


def make_policy(kind: str, ad: CarRacingAdapter, rnd: random.Random,
                student: Optional[Student]) -> Callable[[gp.Observation], Dict[str, float]]:  # fmt: skip
    state = {"steer": 0.0, "smooth": 0.0}

    def pol(obs: gp.Observation) -> Dict[str, float]:
        out = _pol(obs)
        if obs.frame_id >= SKIP:  # the zoom-in steps are not driving
            steers.append(out["steer"])
        return out

    steers = pol.steers = []

    def _pol(obs: gp.Observation) -> Dict[str, float]:
        if kind == "teacher":
            return teacher(ad, rnd)
        if kind == "smooth_teacher":  # v2 teacher with the shared speed rule
            return {
                "steer": smooth_teacher_steer(ad, state),
                **speed_rule(obs.info["speed"]),
            }
        if (
            kind == "teacher_rule"
        ):  # the teacher's steering with the shared speed rule (best case at a set speed)
            return {"steer": teacher(ad, rnd)["steer"], **speed_rule(obs.info["speed"])}
        if kind == "straight":
            s = 0.0
        elif kind == "random":
            if obs.frame_id % 10 == 0:
                state["steer"] = rnd.choice(list(STEER_BINS.values()))
            s = state["steer"]
        elif kind == "student_smooth":
            state["smooth"] = s = smooth_steer(
                state["smooth"], student.steer_expected(obs.image)
            )
        else:
            s = student.steer(obs.image)
        return {"steer": s, **speed_rule(obs.info["speed"])}

    return pol


SOURCE = {
    "teacher": "teacher",
    "teacher_rule": "teacher",
    "smooth_teacher": "teacher",
    "student": "hybrid",
    "student_smooth": "hybrid",
    "straight": "baseline",
    "random": "baseline",
}


def write_video(frames: list, path: Path, label: str, row: dict) -> None:
    """The run at real game speed: 50 game steps/s rendered, encoded at 30 fps."""
    import subprocess

    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", 18
        )
    except OSError:
        font = ImageFont.load_default()
    h, w = frames[0].shape[:2]
    enc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "50", "-i", "-", "-r", "30",
         "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         str(path)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    text = f"AI steers from the picture · {label} · {row['progress']:.0%} covered"
    for f in frames:
        img = Image.fromarray(f)
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle(
            (8, 8, 16 + d.textlength(text, font=font), 38), 8, fill=(12, 14, 22, 190)
        )
        d.text((14, 12), text, font=font, fill=(255, 255, 255, 255))
        enc.stdin.write(img.tobytes())
    enc.stdin.close()
    enc.wait()


def evaluate(args) -> dict:
    ad = CarRacingAdapter()
    student = (
        Student(Path(args.bundle))
        if args.controller in ("student", "student_smooth")
        else None
    )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for k, seed in enumerate(parse_seeds(args.seeds)):
        rnd = random.Random(seed)
        ad.video = [] if (args.video and k == 0) else None
        rec = gp.EventRecorder(out / f"events-{args.controller}-{seed}.jsonl")
        pol = make_policy(args.controller, ad, rnd, student)
        loop = gp.ControlLoop(
            ad, pol, SOURCE[args.controller], rec, max_steps=STEPS + 5
        )
        r = loop.run(seed, "drive")
        rec.close()
        row = {"seed": seed, "reason": r["reason"], **r["status"], **wobble(pol.steers)}
        results.append(row)
        print(json.dumps(row), flush=True)
        if ad.video:
            write_video(
                ad.video, Path(args.video), f"{args.controller} · track {seed}", row
            )
            ad.video = None
    ad.env.close()
    n = len(results)
    summary = {
        "controller": args.controller,
        "bundle": args.bundle,
        "tracks": n,
        "mean_progress": round(sum(r["progress"] for r in results) / n, 4),
        "laps": sum(r["lap"] for r in results),
        "mean_grass_share": round(sum(r["grass_share"] for r in results) / n, 4),
        "mean_abs_dsteer": round(sum(r["mean_abs_dsteer"] for r in results) / n, 4),
        "flips_per_100": round(sum(r["flips_per_100"] for r in results) / n, 2),
        "visible_flips_per_100": round(
            sum(r["visible_flips_per_100"] for r in results) / n, 2
        ),
        "visible_swings_per_100": round(
            sum(r["visible_swings_per_100"] for r in results) / n, 2
        ),
        "results": results,
    }
    (out / f"summary-{args.controller}.json").write_text(json.dumps(summary, indent=1))
    return summary


def record(args) -> dict:
    """Teacher data (with small steering disturbances so recoveries are seen) or, with
    ``--bundle`` and ``--beta``, a DAgger round: the student drives ``1-beta`` of the
    steps and the teacher labels every saved picture."""
    from PIL import Image

    ad = CarRacingAdapter()
    student = Student(Path(args.bundle)) if args.bundle else None
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    n, counts, ep = 0, {}, 0
    tf = open(out / "truth.jsonl", "w")
    for seed in parse_seeds(args.seeds):
        ep += 1
        rnd = random.Random(seed * 7 + 1)
        wobble = {"left": 0}
        tstate: dict = {}  # the smooth teacher's eased hands (one per track)

        def pol(
            obs: gp.Observation, ep=ep, rnd=rnd, wobble=wobble, tstate=tstate
        ) -> Dict[str, float]:
            nonlocal n
            if args.smooth_teacher:  # v2: calm labels (with the shared speed rule)
                label = {
                    "steer": smooth_teacher_steer(ad, tstate),
                    **speed_rule(obs.info["speed"]),
                }
            else:
                label = teacher(ad, rnd)
            act = dict(label)
            if (
                args.speed_rule
            ):  # the teacher steers, the shared speed rule holds CR_TARGET_KMH
                act = {"steer": label["steer"], **speed_rule(obs.info["speed"])}
            if student is not None and rnd.random() >= args.beta:
                act = {
                    "steer": student.steer(obs.image),
                    **speed_rule(obs.info["speed"]),
                }
            elif args.perturb and wobble["left"] <= 0 and rnd.random() < args.perturb:
                wobble.update(left=rnd.randint(4, 10), s=rnd.choice([-0.8, 0.8]))
            if wobble["left"] > 0:  # a short push off the line, not saved as an example
                wobble["left"] -= 1
                return {**act, "steer": wobble["s"]}
            if obs.frame_id % args.every == 0:
                name = f"frame_{n:06d}.png"
                Image.fromarray(obs.image).save(out / name)
                sc = steer_bin(label["steer"])
                tf.write(json.dumps({"frame": name, "episode": ep, "seed": seed, "scene": sc,
                                     "teacher_steer": round(label["steer"], 3)}) + "\n")  # fmt: skip
                counts[sc] = counts.get(sc, 0) + 1
                n += 1
            return act

        rec = gp.EventRecorder(None)
        r = gp.ControlLoop(ad, pol, "teacher" if student is None else "hybrid", rec,
                           max_steps=STEPS + 5).run(seed, "record")  # fmt: skip
        print(json.dumps({"seed": seed, **r["status"], "frames": n}), flush=True)
    tf.close()
    ad.env.close()
    summary = {"simulator": "carracing_drive", "frames": n, "scenes": counts,
               "seeds": args.seeds, "beta": args.beta if student else None}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--seeds", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--every", type=int, default=2)
    r.add_argument("--perturb", type=float, default=0.02)
    r.add_argument("--bundle")
    r.add_argument("--beta", type=float, default=0.5)
    r.add_argument(
        "--speed-rule",
        action="store_true",
        help="teacher steering + the shared speed rule (CR_TARGET_KMH)",
    )
    r.add_argument(
        "--smooth-teacher",
        action="store_true",
        help="v2: the smooth teacher labels (no jitter)",
    )
    e = sub.add_parser("eval")
    e.add_argument("--controller", choices=sorted(SOURCE), required=True)
    e.add_argument("--bundle")
    e.add_argument("--seeds", required=True)
    e.add_argument("--out", default=".dev-data/sims/runs/crd-eval")
    e.add_argument("--video", help="save the first track's run as an .mp4")
    a = p.parse_args(argv)
    res = record(a) if a.cmd == "record" else evaluate(a)
    print(json.dumps({k: v for k, v in res.items() if k != "results"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
