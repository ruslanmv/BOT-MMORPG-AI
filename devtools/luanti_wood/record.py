"""Record labelled pictures for the wood player's eyes (dev only): picture + what is where + how far.

Each picture comes from a training world (never a test world). Labels are the game's own raycasts (dev mod), 32 x 18
cells: kind (sky, solid, leaves, trunk, water) and distance. A picture is kept only when the view stood still.

    python devtools/luanti_wood/record.py --seeds 1001-1020 --out .dev-data/luanti-wood/train --worker 0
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

COLS, ROWS, SUB, RANGE = 32, 18, 3, 60
WOODS = (
    "deciduous_forest",
    "coniferous_forest",
    "taiga",
    "savanna",
    "rainforest",
    "rainforest_swamp",
)
TREES = [
    "default:tree",
    "default:jungletree",
    "default:pine_tree",
    "default:acacia_tree",
    "default:aspen_tree",
]
OTHER = [
    "default:dirt",
    "default:sapling",
    "default:apple",
    "default:cobble",
    "default:leaves",
    "default:stick",
]


def seeds_of(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def still(g, tries=14):
    """Wait until the picture stops changing (land loaded, player landed); return it, or None."""
    prev = None
    for _ in range(tries):
        im = g.shot()
        small = im[::6, ::6].astype(np.int16)
        if prev is not None and (np.abs(small - prev).max(2) > 14).mean() < 0.004:
            return im
        prev = small
        time.sleep(0.07)
    return None


def not_loaded(im, lab) -> float:
    """Share of the cells that should show blocks (within 50) but still show plain sky: the land has not arrived yet."""
    h, w = im.shape[0] // ROWS, im.shape[1] // COLS
    c = im[: h * ROWS, : w * COLS].reshape(ROWS, h, COLS, w, 3).astype(np.float32)
    mean, std = c.mean((1, 3)), c.std((1, 3)).mean(2)
    kinds = np.array(list(lab["kinds"])).reshape(ROWS, COLS)
    solid = np.isin(kinds, ["1", "2", "3"]) & (
        np.array(lab["dists"]).reshape(ROWS, COLS) < 50
    )
    solid[ROWS - 3 :] = False  # the hotbar and the hand
    sky = (mean[..., 2] - mean[..., 0] > 22) & (std < 4.5)
    return float((solid & sky).sum() / max(1, solid.sum())) if solid.sum() > 12 else 0.0


def views(rnd, trunks, spots, n):
    """n views around one place: random, toward a tree, and right at a trunk (some logs already gone)."""
    tr = np.array(trunks, float) if len(trunks) else np.zeros((0, 3))
    out = []
    for _ in range(n):
        r = rnd.random()
        chop = []
        q = rnd.choice(spots)
        x, y, z = q[0], q[1] + 0.51, q[2]
        yaw, pitch = rnd.uniform(0, 2 * math.pi), math.radians(rnd.gauss(4, 12))
        if len(tr):
            near = [
                s
                for s in spots
                if 1.6 < np.hypot(tr[:, 0] - s[0], tr[:, 2] - s[2]).min() < 28
            ]
            if r < 0.45 and near:
                q = rnd.choice(near)
                x, y, z = q[0], q[1] + 0.51, q[2]
                d = np.hypot(tr[:, 0] - x, tr[:, 2] - z)
                k = tr[rnd.choice(np.argsort(d)[:12].tolist())]
                yaw = math.atan2(-(k[0] - x), k[2] - z) + math.radians(
                    rnd.uniform(-50, 50)
                )
                pitch = math.radians(rnd.uniform(-25, 30))
            elif r < 0.82:
                k = tr[rnd.randrange(len(tr))]
                a, d = rnd.uniform(0, 2 * math.pi), rnd.uniform(1.2, 4.2)
                x, z = k[0] + math.cos(a) * d, k[2] + math.sin(a) * d
                y = None  # stand on the ground there
                yaw = math.atan2(-(k[0] - x), k[2] - z) + math.radians(rnd.gauss(0, 14))
                pitch = math.radians(rnd.uniform(-62, 58))
                if rnd.random() < 0.55:
                    col = tr[
                        (np.abs(tr[:, 0] - k[0]) < 1.5)
                        & (np.abs(tr[:, 2] - k[2]) < 1.5)
                        & (tr[:, 1] < tr[:, 1].min() + 60)
                    ]
                    col = col[np.argsort(col[:, 1])][:8]
                    chop = [c.astype(int).tolist() for c in col if rnd.random() < 0.4]
        out.append(
            {
                "x": float(x),
                "y": y,
                "z": float(z),
                "yaw": float(yaw % (2 * math.pi)),
                "pitch": float(pitch),
                "chop": chop,
            }
        )
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--worker", type=int, default=0)
    ap.add_argument("--places", type=int, default=7, help="places per world")
    ap.add_argument("--per-place", type=int, default=20)
    a = ap.parse_args(argv)
    out = Path(a.out)
    (out / "img").mkdir(parents=True, exist_ok=True)
    for seed in seeds_of(a.seeds):
        meta = out / f"w{seed}.jsonl"
        if meta.exists():
            continue
        t0, rnd, rows, kept, tried = time.time(), random.Random(seed), [], 0, 0
        work = out / f"work-{a.worker}"
        work.mkdir(parents=True, exist_ok=True)
        try:
            with Game(
                work,
                seed,
                display=f":{110 + a.worker}",
                port=30200 + a.worker,
                fps_max=16,
            ) as g:
                # a balanced mix: one place per kind of forest the world has, one without trees
                at = [
                    [rnd.randint(-2600, 2600), rnd.randint(-2600, 2600)]
                    for _ in range(500)
                ]
                by = {}
                for q, (name, level) in zip(at, g.cmd("biomes", at=at)["biomes"]):
                    if level:
                        by.setdefault(name if name in WOODS else "open", []).append(q)
                kinds = [k for k in by if k != "open"]
                rnd.shuffle(kinds)
                todo = (kinds * a.places)[: a.places - 1] + ["open"]
                places = 0
                for kind in todo:
                    trunks, spots = [], []
                    for cx, cz in [
                        by[kind].pop() for _ in range(min(4, len(by.get(kind, []))))
                    ]:
                        try:
                            s = g.cmd(
                                "survey",
                                x=cx,
                                z=cz,
                                r=36,
                                y1=100,
                                seed=rnd.randint(1, 10**6),
                                timeout=45,
                            )
                        except TimeoutError:
                            continue
                        trunks, spots = s.get("trunks") or [], s.get("spots") or []
                        if len(spots) >= 12 and (kind == "open" or len(trunks) >= 8):
                            break
                        spots = []
                    if not spots:
                        continue
                    places += 1
                    g.cmd("time", tod=round(rnd.uniform(0.24, 0.76), 3))
                    n = a.per_place if trunks else a.per_place // 2
                    vs = views(rnd, trunks, spots, n)
                    # keep neighbours together, so the land around is already loaded for most views
                    vs.sort(key=lambda v: (round(v["x"] / 24), round(v["z"] / 24)))
                    for i, v in enumerate(vs):
                        if i % 3 == 0:
                            r = rnd.random()
                            item = (
                                ""
                                if r < 0.5
                                else (
                                    rnd.choice(TREES) + f" {rnd.randint(1, 12)}"
                                    if r < 0.8
                                    else rnd.choice(OTHER)
                                )
                            )
                            g.cmd("hold", item=item)
                        if v["chop"]:
                            g.cmd("chop", logs=v["chop"])
                        r = g.cmd(
                            "place",
                            x=v["x"],
                            y=v["y"],
                            z=v["z"],
                            yaw=v["yaw"],
                            pitch=v["pitch"],
                        )
                        if not r.get("ok"):
                            continue
                        tried += 1
                        time.sleep(0.16)
                        lab = None
                        for attempt in range(7):
                            im = still(g)
                            if im is None:
                                continue
                            lab = g.cmd(
                                "label", cols=COLS, rows=ROWS, sub=SUB, range=RANGE
                            )
                            im2 = g.shot()
                            moved = (
                                np.abs(
                                    im2[::6, ::6].astype(np.int16) - im[::6, ::6]
                                ).max(2)
                                > 14
                            ).mean() > 0.006
                            if not moved and not_loaded(im, lab) < 0.03:
                                break
                            lab = None
                            time.sleep(0.12 + 0.12 * attempt)
                        if lab is None:
                            continue
                        name = f"w{seed}-{len(rows):04d}.jpg"
                        cv2.imwrite(str(out / "img" / name), cv2.resize(im[..., ::-1], (384, 216), interpolation=cv2.INTER_AREA),
                                    [cv2.IMWRITE_JPEG_QUALITY, 93])  # fmt: skip
                        rows.append({"img": name, "world": seed, "place": places, "biome": kind, "kinds": lab["kinds"], "dists": lab["dists"],
                                     "yaw": round(lab["yaw"], 4), "pitch": round(lab["pitch"], 4), "node": lab.get("node"),
                                     "center": lab["kind"], "center_dist": round(lab["dist"], 2)})  # fmt: skip
                        kept += 1
        except (RuntimeError, TimeoutError) as e:
            print(json.dumps({"world": seed, "error": str(e)[:160]}), flush=True)
        tmp = meta.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
        tmp.replace(meta)
        shutil.rmtree(work, ignore_errors=True)
        cells = "".join(r["kinds"] for r in rows)
        print(json.dumps({"world": seed, "kept": kept, "tried": tried, "seconds": round(time.time() - t0),
                          "with_trunk": sum("3" in r["kinds"] for r in rows),
                          "trunk_cells": round(cells.count("3") / max(1, len(cells)), 4)}), flush=True)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
