"""G05 LunarLander: can a model land from the picture alone? (development only)

LunarLander (Gymnasium, MIT) runs through the G04 safe controller
(``bot_mmorpg.plugins.gameplay``). A single picture does not show speed, so the student
sees a small grey "motion picture": the frame now, 2 steps ago and 4 steps ago in the red,
green and blue channels (150x100). It never sees the game's state numbers.

Pilots:

* ``teacher`` -- Gymnasium's built-in heuristic autopilot (reads the state: privileged)
* ``student`` -- learned engine choice from the motion picture
* ``noop``    -- engines off (free fall)
* ``random``  -- a random engine every step

Score per flight (standard start, up to 1000 steps): landed safely (came to rest without
crashing), landed on the pad (between the flags), and the game's own return.

    PY=.dev-data/sims/venv-metadrive/bin/python
    $PY devtools/sim_games/lunar_pilot.py record --seeds 100-299 --out .dev-data/sims/runs/llp-train
    $PY devtools/sim_games/lunar_pilot.py eval --controller student --bundle B --seeds 1000-1019
"""

from __future__ import annotations

import argparse
import json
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
SIZE = (150, 100)  # w, h of the student's picture
ACTIONS = ["noop", "left", "main", "right"]  # Gymnasium's discrete actions 0..3


def parse_seeds(text: str) -> List[int]:
    out: List[int] = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


def motion_picture(grey_frames: list):
    """Stack the frame now, 2 and 4 steps ago into one RGB picture (motion as colour)."""
    import numpy as np

    now = grey_frames[-1]
    two = grey_frames[-3] if len(grey_frames) >= 3 else grey_frames[0]
    four = grey_frames[-5] if len(grey_frames) >= 5 else grey_frames[0]
    return np.stack([now, two, four], axis=-1)


def to_action(choice: str) -> Dict[str, float]:
    return {
        "main": choice == "main",
        "left": choice == "left",
        "right": choice == "right",
    }


class LunarAdapter(gp.GameAdapter):
    game_id = "lunarlander"

    def __init__(self) -> None:
        super().__init__()
        import gymnasium as gym

        self.env = gym.make("LunarLander-v3", render_mode="rgb_array")
        self.video: Optional[list] = None

    def _grab(self) -> None:
        import numpy as np
        from PIL import Image

        rgb = self.env.render()
        if self.video is not None:
            self.video.append(rgb)
        g = Image.fromarray(rgb).convert("L").resize(SIZE, Image.BILINEAR)
        self.greys = (self.greys + [np.asarray(g)])[-5:]

    def reset(self, seed: int, challenge: str) -> gp.Observation:
        self.state, _ = self.env.reset(seed=seed)
        self.frame, self.steps, self.ret, self.greys = 0, 0, 0.0, []
        self.done, self.outcome = False, None
        self._grab()
        return self.observe()

    def observe(self) -> gp.Observation:
        return gp.Observation(
            self.frame, time.monotonic(), motion_picture(self.greys), {}
        )

    def allowed_actions(self) -> List[gp.ActionSpec]:
        return [gp.ActionSpec(n, 0, 1, boolean=True) for n in ("main", "left", "right")]

    def step(self, action: Dict[str, float]) -> None:
        if self.done:
            return
        a = (
            2
            if action["main"]
            else (1 if action["left"] else (3 if action["right"] else 0))
        )
        self.state, r, term, trunc, _ = self.env.step(a)
        self.ret += float(r)
        self.frame += 1
        self.steps += 1
        self._grab()
        if term or trunc:
            self.done = True
            u = self.env.unwrapped
            x = float(u.lander.position[0])
            if u.game_over or abs(self.state[0]) >= 1.0:
                self.outcome = "crashed"
            elif not u.lander.awake:
                on_pad = u.helipad_x1 <= x <= u.helipad_x2
                self.outcome = "landed_on_pad" if on_pad else "landed_off_pad"
            else:
                self.outcome = "timeout"

    def status(self) -> Dict[str, Any]:
        return {"done": self.done, "outcome": self.outcome, "return": round(self.ret, 1),
                "steps": self.steps}  # fmt: skip

    def evaluator_truth(self) -> Dict[str, Any]:
        return {"state": [round(float(v), 3) for v in self.state]}

    def stop(self) -> None:
        pass


def teacher_choice(ad: LunarAdapter) -> str:
    from gymnasium.envs.box2d.lunar_lander import heuristic

    return ACTIONS[int(heuristic(ad.env.unwrapped, ad.state))]


class Student:
    def __init__(self, bundle: Path) -> None:
        import torch

        from bot_mmorpg.plugins.ai_training import export as ex

        self.torch = torch
        self.model, man = ex.load_bundle(bundle)
        self.model.eval()
        self.classes = man["label_schema"]["classes"]
        self.h, self.w = man["preprocessing"]["input_shape"][:2]
        with torch.no_grad():  # warm up once, so the first real decision is not slow
            self.model(torch.zeros(1, 3, self.h, self.w))

    def choose(self, image) -> str:
        with self.torch.no_grad():
            t = (
                self.torch.from_numpy(image.copy()[None])
                .permute(0, 3, 1, 2)
                .float()
                .div(255)
            )
            return self.classes[int(self.model(t)[0].argmax())]


SOURCE = {
    "teacher": "teacher",
    "student": "policy",
    "noop": "baseline",
    "random": "baseline",
}


def make_policy(kind: str, ad: LunarAdapter, rnd: random.Random,
                student: Optional[Student]) -> Callable[[gp.Observation], Dict[str, float]]:  # fmt: skip
    def pol(obs: gp.Observation) -> Dict[str, float]:
        if kind == "teacher":
            return to_action(teacher_choice(ad))
        if kind == "noop":
            return to_action("noop")
        if kind == "random":
            return to_action(rnd.choice(ACTIONS))
        return to_action(student.choose(obs.image))

    return pol


def write_video(frames: list, path: Path, text: str) -> None:
    """The flight at real game speed (50 steps/s rendered, encoded at 30 fps)."""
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
    ad = LunarAdapter()
    student = Student(Path(args.bundle)) if args.controller == "student" else None
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for k, seed in enumerate(parse_seeds(args.seeds)):
        rnd = random.Random(seed)
        ad.video = [] if (args.video and k < args.video_flights) else None
        rec = gp.EventRecorder(out / f"events-{args.controller}-{seed}.jsonl")
        r = gp.ControlLoop(ad, make_policy(args.controller, ad, rnd, student),
                           SOURCE[args.controller], rec, max_steps=STEPS + 5).run(seed, "land")  # fmt: skip
        rec.close()
        row = {"seed": seed, "reason": r["reason"], **r["status"]}
        results.append(row)
        print(json.dumps(row), flush=True)
        if ad.video:
            frames = getattr(evaluate, "_frames", []) + ad.video
            evaluate._frames = frames  # type: ignore[attr-defined]
    if args.video and getattr(evaluate, "_frames", None):
        write_video(evaluate._frames, Path(args.video),
                    "AI lands from the picture alone · flights it never saw")  # fmt: skip
    ad.env.close()
    n = len(results)
    count = lambda *o: sum(r["outcome"] in o for r in results)  # noqa: E731
    summary = {
        "controller": args.controller, "bundle": args.bundle, "flights": n,
        "landed_safely": count("landed_on_pad", "landed_off_pad"),
        "landed_on_pad": count("landed_on_pad"), "crashed": count("crashed"),
        "timeout": count("timeout"),
        "mean_return": round(sum(r["return"] for r in results) / n, 1), "results": results,
    }  # fmt: skip
    (out / f"summary-{args.controller}.json").write_text(json.dumps(summary, indent=1))
    return summary


def record(args) -> dict:
    """Teacher flights with occasional random engine bursts (so recoveries are seen) or,
    with ``--bundle`` and ``--beta``, a DAgger round: the student flies ``1-beta`` of the
    steps and the teacher labels every saved picture."""
    from PIL import Image

    ad = LunarAdapter()
    student = Student(Path(args.bundle)) if args.bundle else None
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    n, counts, outcomes = 0, {}, {}
    tf = open(out / "truth.jsonl", "w")
    for ep, seed in enumerate(parse_seeds(args.seeds), start=1):
        rnd = random.Random(seed * 13 + 5)
        burst = {"left": 0, "a": "noop"}

        def pol(
            obs: gp.Observation, ep=ep, seed=seed, rnd=rnd, burst=burst
        ) -> Dict[str, float]:
            nonlocal n
            label = teacher_choice(ad)
            choice = label
            if student is not None and rnd.random() >= args.beta:
                choice = student.choose(obs.image)
            if burst["left"] <= 0 and args.perturb and rnd.random() < args.perturb:
                burst.update(left=rnd.randint(3, 10), a=rnd.choice(ACTIONS))
            if burst["left"] > 0:  # a short random burst, not saved as an example
                burst["left"] -= 1
                return to_action(burst["a"])
            if obs.frame_id % args.every == 0:
                name = f"frame_{n:06d}.png"
                Image.fromarray(obs.image).save(out / name)
                tf.write(json.dumps({"frame": name, "episode": ep, "seed": seed,
                                     "scene": label}) + "\n")  # fmt: skip
                counts[label] = counts.get(label, 0) + 1
                n += 1
            return to_action(choice)

        r = gp.ControlLoop(ad, pol, "teacher" if student is None else "hybrid",
                           gp.EventRecorder(None), max_steps=STEPS + 5).run(seed, "record")  # fmt: skip
        o = r["status"]["outcome"]
        outcomes[o] = outcomes.get(o, 0) + 1
        if ep % 20 == 0:
            print(
                json.dumps({"flights": ep, "frames": n, "outcomes": outcomes}),
                flush=True,
            )
    tf.close()
    ad.env.close()
    summary = {"simulator": "lunar_pilot", "frames": n, "scenes": counts, "outcomes": outcomes,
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
    r.add_argument("--perturb", type=float, default=0.01)
    r.add_argument("--bundle")
    r.add_argument("--beta", type=float, default=0.5)
    e = sub.add_parser("eval")
    e.add_argument("--controller", choices=sorted(SOURCE), required=True)
    e.add_argument("--bundle")
    e.add_argument("--seeds", required=True)
    e.add_argument("--out", default=".dev-data/sims/runs/llp-eval")
    e.add_argument("--video", help="save the first flights as one .mp4")
    e.add_argument("--video-flights", type=int, default=3)
    a = p.parse_args(argv)
    res = record(a) if a.cmd == "record" else evaluate(a)
    print(json.dumps({k: v for k, v in res.items() if k != "results"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
