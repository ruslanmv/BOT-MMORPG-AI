"""highway-env play task: can a model drive in traffic from the top-down picture alone? (development only)

highway-env (Gymnasium, MIT), 4 lanes, 30 cars, 60 s per episode, 2 decisions per second (DiscreteMetaAction:
0 lane left, 1 keep, 2 lane right, 3 faster, 4 slower). Drivers:

* ``teacher``  reads the true traffic (privileged, never shipped): keeps a safe gap, overtakes when a
  neighbouring lane is free, otherwise slows down.
* ``student``  the learned model: one of the 5 moves from the 600x150 top-down picture only.
* ``keep``     always "keep lane" (the default cruise of highway-env).
* ``random``   a random move each step.

Score per episode: metres driven before a crash or the end (higher is better) and whether it crashed.

    PY=.dev-data/sims/venv-metadrive/bin/python
    xvfb-run -a $PY devtools/sim_games/hw_drive.py eval --driver teacher --seeds 500-509 --out OUT
    xvfb-run -a $PY devtools/sim_games/hw_drive.py record --seeds 100-139 --out RUN [--bundle B --beta 0.5]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from highway_run import make_env  # noqa: E402

MOVES = ["lane_left", "keep", "lane_right", "faster", "slower"]
SAFE_AHEAD, SAFE_BEHIND, CRUISE = 30.0, 12.0, 28.0


def parse_seeds(text: str) -> List[int]:
    out: List[int] = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


def gaps(env, lane: int):
    """Distance to the nearest car ahead and behind in ``lane`` (None if none)."""
    me = env.unwrapped.vehicle
    ahead = behind = None
    for v in env.unwrapped.road.vehicles:
        if v is me or v.lane_index[2] != lane:
            continue
        d = v.position[0] - me.position[0]
        if d >= 0 and (ahead is None or d < ahead):
            ahead = d
        if d < 0 and (behind is None or -d < behind):
            behind = -d
    return ahead, behind


def teacher(env) -> int:
    me = env.unwrapped.vehicle
    lane, n = me.lane_index[2], 4
    ahead, _ = gaps(env, lane)
    if ahead is None or ahead > SAFE_AHEAD:
        return 3 if me.speed < CRUISE else 1
    for side, move in ((lane - 1, 0), (lane + 1, 2)):  # prefer overtaking on the left
        if 0 <= side < n:
            a, b = gaps(env, side)
            if (a is None or a > SAFE_AHEAD) and (b is None or b > SAFE_BEHIND):
                return move
    return 4


class Student:
    def __init__(self, bundle: Path) -> None:
        import torch

        from bot_mmorpg.plugins.ai_training import export as ex

        self.torch = torch
        self.model, man = ex.load_bundle(bundle)
        self.model.eval()
        self.classes = man["label_schema"]["classes"]
        self.h, self.w = man["preprocessing"]["input_shape"][:2]
        with torch.no_grad():
            self.model(torch.zeros(1, 3, self.h, self.w))

    def decide(self, image) -> Dict[str, Any]:
        import numpy as np
        from PIL import Image

        x = np.asarray(Image.fromarray(image).resize((self.w, self.h)))
        t = self.torch.from_numpy(x.copy()[None]).permute(0, 3, 1, 2).float().div(255)
        with self.torch.no_grad():
            p = self.torch.softmax(self.model(t)[0], 0).tolist()
        k = int(max(range(len(p)), key=p.__getitem__))
        return {"move": MOVES.index(self.classes[k]), "class": self.classes[k], "confidence": round(p[k], 4),
                "probabilities": {c: round(v, 4) for c, v in zip(self.classes, p)}}  # fmt: skip


def episode(
    seed: int, driver: str, student: Optional[Student], log: Optional[Path] = None
) -> Dict[str, Any]:
    env = make_env(seed)
    env.reset(seed=seed)
    rnd = random.Random(seed)
    x0 = float(env.unwrapped.vehicle.position[0])
    rows, crashed, steps, t0 = [], False, 0, time.monotonic()
    while True:
        d = None
        if driver == "teacher":
            a = teacher(env)
        elif driver == "keep":
            a = 1
        elif driver == "random":
            a = rnd.randrange(5)
        else:
            d = student.decide(env.render())
            a = d["move"]
        _obs, _r, term, trunc, info = env.step(a)
        steps += 1
        crashed = bool(info.get("crashed", False))
        dist = float(env.unwrapped.vehicle.position[0]) - x0
        if log is not None:
            rows.append({"schema": "play-events.v1", "kind": "decision", "step": steps - 1, "t_game": round((steps - 1) / 2, 2),
                         "action": {"move": MOVES[a]}, "decision": d, "speed": round(float(info.get("speed", 0)), 2),
                         "lane": int(env.unwrapped.vehicle.lane_index[2]), "distance_m": round(dist, 1),
                         "crashed": crashed})  # fmt: skip
        if term or trunc:
            break
    env.close()
    res = {"seed": seed, "driver": driver, "distance_m": round(dist, 1), "crashed": crashed, "steps": steps,
           "seconds": round(time.monotonic() - t0, 1)}  # fmt: skip
    if log is not None:
        rows.append({"schema": "play-events.v1", "kind": "result", **res})
        log.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return res


def evaluate(a) -> Dict[str, Any]:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    student = Student(Path(a.bundle)) if a.driver == "student" else None
    res = []
    for s in parse_seeds(a.seeds):
        r = episode(
            s,
            a.driver,
            student,
            out / f"play-events-{s}.jsonl" if a.driver == "student" else None,
        )
        res.append(r)
        print(json.dumps(r), flush=True)
    summ = {"driver": a.driver, "episodes": len(res), "mean_distance_m": round(sum(r["distance_m"] for r in res) / len(res), 1),
            "crashes": sum(r["crashed"] for r in res), "results": res}  # fmt: skip
    (out / f"summary-{a.driver}.json").write_text(json.dumps(summ, indent=1))
    return summ


def record(a) -> Dict[str, Any]:
    """Teacher-labelled pictures (or a DAgger round: the student drives part of the time, the teacher labels)."""
    from PIL import Image

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    student = Student(Path(a.bundle)) if a.bundle else None
    n, counts = 0, {}
    with open(out / "truth.jsonl", "w") as tf:
        for s in parse_seeds(a.seeds):
            env = make_env(s)
            env.reset(seed=s)
            rnd = random.Random(s)
            while True:
                img = env.render()
                label = teacher(env)
                act = label
                if student is not None and rnd.random() > a.beta:
                    act = student.decide(img)["move"]
                elif rnd.random() < a.perturb:  # small mistakes so recoveries are seen
                    act = rnd.randrange(5)
                name = f"frame_{n:05d}.png"
                Image.fromarray(img).save(out / name)
                tf.write(
                    json.dumps(
                        {"frame": name, "episode": f"seed{s}", "scene": MOVES[label]}
                    )
                    + "\n"
                )
                counts[MOVES[label]] = counts.get(MOVES[label], 0) + 1
                n += 1
                _o, _r, term, trunc, info = env.step(act)
                if term or trunc:
                    break
            env.close()
    summ = {
        "simulator": "highway_drive",
        "frames": n,
        "scenes": counts,
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summ, indent=2))
    print(json.dumps(summ))
    return summ


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("eval")
    e.add_argument(
        "--driver", choices=["teacher", "student", "keep", "random"], required=True
    )
    e.add_argument("--bundle")
    e.add_argument("--seeds", required=True)
    e.add_argument("--out", required=True)
    r = sub.add_parser("record")
    r.add_argument("--seeds", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--bundle")
    r.add_argument("--beta", type=float, default=0.5)
    r.add_argument("--perturb", type=float, default=0.05)
    a = p.parse_args(argv)
    (evaluate if a.cmd == "eval" else record)(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
