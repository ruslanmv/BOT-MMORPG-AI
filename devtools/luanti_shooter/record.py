"""Record labelled pictures for the shooter's eyes (dev only): where are people, friend or enemy, and the world around.

Still soldiers with the game's own bodies, guns and movements stand in the training maps. Labels are exact (dev mod "arena").

    python devtools/luanti_shooter/record.py --map littletown --seeds 1-6 --out .dev-data/luanti-shooter/train --worker 0
"""

from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from game import Game

COLS, ROWS = 28, 16
TRAIN_MAPS = ("littletown", "village", "town", "csgo_map1")


def seeds_of(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def wait_map(g, seconds=45):
    t = time.time()
    while time.time() - t < seconds:
        if g.cmd("ping").get("map"):
            return
        time.sleep(0.4)
    raise RuntimeError("no map")


def still(g, tries=16):
    prev = None
    for _ in range(tries):
        im = g.shot()
        small = im[::6, ::6].astype(np.int16)
        if prev is not None and (np.abs(small - prev).max(2) > 14).mean() < 0.004:
            return im
        prev = small
        time.sleep(0.06)
    return None


def save(out, name, im, row, rows):
    cv2.imwrite(
        str(out / "img" / name),
        im[..., ::-1],
        [
            cv2.IMWRITE_JPEG_QUALITY,
            94,
            cv2.IMWRITE_JPEG_SAMPLING_FACTOR,
            0x111111,
        ],  # full colour: a sleeve is 3 pixels
    )
    rows.append({"img": name, **row})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--map", required=True, choices=TRAIN_MAPS)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--worker", type=int, default=0)
    ap.add_argument("--n", type=int, default=150, help="pictures per seed")
    a = ap.parse_args(argv)
    out = Path(a.out)
    (out / "img").mkdir(parents=True, exist_ok=True)
    for seed in seeds_of(a.seeds):
        tag = f"{a.map}-{seed}"
        meta = out / f"{tag}.jsonl"
        if meta.exists():
            continue
        t0, rnd, rows, tried = time.time(), random.Random(f"{a.map}{seed}"), [], 0
        work = out / f"work-{a.worker}"
        work.mkdir(parents=True, exist_ok=True)
        with Game(
            work,
            seed,
            map_name=a.map,
            display=f":{170 + a.worker}",
            port=30700 + a.worker,
            fps_max=20,
            extra={"arena_safe": "true"},
        ) as g:
            wait_map(g)
            time.sleep(3)
            g.cmd("nobots")
            spots = g.cmd("spots", n=900, tries=30000, seed=seed)["spots"]
            while len(rows) < a.n and tried < a.n * 2.5:
                if tried % 25 == 0:
                    g.cmd(
                        "time",
                        tod=round(rnd.choice([0.24, rnd.uniform(0.22, 0.78)]), 3),
                    )
                    cam0 = rnd.choice(spots)
                    here = [
                        s for s in spots if math.dist(s, cam0) < 40
                    ]  # neighbours: the land is already on the screen
                tried += 1
                cam = rnd.choice(here)
                yaw = rnd.uniform(0, 2 * math.pi)
                people = []
                near = [s for s in here if 1.5 < math.dist(s, cam) < 34]
                if rnd.random() < 0.8:  # most of them in front of us
                    front = [
                        s
                        for s in near
                        if math.cos(math.atan2(-(s[0] - cam[0]), s[2] - cam[2]) - yaw)
                        > 0.72
                    ]
                    near = front or near
                rnd.shuffle(near)
                want = rnd.choice([0, 1, 2, 3, 4, 6, 8])
                for s in near:
                    if len(people) >= want:
                        break
                    q = {"x": s[0] + rnd.uniform(-0.3, 0.3), "y": s[1], "z": s[2] + rnd.uniform(-0.3, 0.3), "team": rnd.choice(["blue", "red"]),
                         "yaw": rnd.uniform(0, 2 * math.pi), "pose": rnd.choice(["stand", "walk", "walk", "mine", "walk_mine"]),
                         "phase": rnd.random(), "gun": rnd.randint(1, 10) if rnd.random() < 0.92 else None}  # fmt: skip
                    people.append(q)
                pitch = rnd.gauss(2, 7)
                if people and rnd.random() < 0.4:  # look roughly at one of them
                    q = rnd.choice(people)
                    yaw = math.atan2(
                        -(q["x"] - cam[0]), q["z"] - cam[2]
                    ) + math.radians(rnd.gauss(0, 22))
                    d = math.hypot(q["x"] - cam[0], q["z"] - cam[2])
                    pitch = math.degrees(math.atan2(cam[1] - q["y"], d)) + rnd.gauss(
                        3, 7
                    )
                g.cmd("stage", people=people)
                g.cmd("look", x=cam[0], y=cam[1] + rnd.choice([0, 0, 0, 0.8]), z=cam[2], fly=True, yaw=yaw % (2 * math.pi),
                      pitch=math.radians(max(-60, min(60, pitch))))  # fmt: skip
                time.sleep(0.22)
                im = still(g)
                if im is None:
                    continue
                lab = g.cmd("label", cols=COLS, rows=ROWS)
                time.sleep(0.03)
                im2 = g.shot()
                if (
                    np.abs(im2[::6, ::6].astype(np.int16) - im[::6, ::6]).max(2) > 14
                ).mean() > 0.004:
                    continue
                save(out, f"{tag}-{len(rows):04d}.jpg", im, {"map": a.map, "seed": seed, "people": lab.get("people") or [],
                     "kinds": lab["kinds"], "dists": lab["dists"], "pitch": round(lab["pitch"], 4)}, rows)  # fmt: skip
        tmp = meta.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
        tmp.replace(meta)
        shutil.rmtree(work, ignore_errors=True)
        n = [q for r in rows for q in r["people"]]
        print(json.dumps({"map": a.map, "seed": seed, "pictures": len(rows), "tried": tried, "seconds": round(time.time() - t0),
                          "friends": sum(q[6] == 1 for q in n), "enemies": sum(q[6] == 2 for q in n)}), flush=True)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
