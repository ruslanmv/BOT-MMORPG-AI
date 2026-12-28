"""Pictures at the edges of real drops in Luanti's free land, labelled from the height of the ground (dev only, no Genshin).

    python devtools/edge_eyes/luanti_edges.py --seeds 66001-66040 --out .dev-data/edge-eyes/luanti --display :83

The picture is taken from behind her, like in the game (2026-12-28; before that through her own eyes, where the ground at her feet is hidden).
For every picture and for the three ways 45 degrees left, ahead, 45 degrees right: after how many metres does the ground fall away DROP metres or more (0: not within FAR)?
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "luanti_wood"))

DROP, FAR = 5.0, 9.0  # metres: a fall that hurts in Luanti; how far is looked
WAYS = (-45, 0, 45)
STEP = 0.25
DOWN = (0.25, 0.55)  # how far the camera looks down, drawn for every picture
BACK = 4.5  # metres the camera needs behind her
R = 48


def edge(high, x: float, z: float, way: float) -> tuple:
    """Walk that way over the height map from (x, z), indices of ``high[z, x]``, NaN = unknown. Returns ("edge", metres to its brink), ("wall", metres), ("open", 0) or ("unknown", metres)."""
    dx, dz = -math.sin(way), math.cos(way)
    n = high.shape[0]

    def at(s):
        # a block reaches half a metre around its middle; always the same way at the border (round() goes to even numbers)
        i, j = math.floor(x + dx * s + 0.5 + 1e-9), math.floor(z + dz * s + 0.5 + 1e-9)
        return high[j, i] if 0 <= i < n and 0 <= j < n else math.nan

    here = at(0)
    for s in np.arange(STEP, FAR + 0.01, STEP):
        h = at(s)
        if math.isnan(h):
            return "unknown", float(s)
        if h - here > 1.01:  # she cannot step up two blocks
            return "wall", float(s)
        if here - h > 1.01:
            # the brink is here, never earlier (2026-12-28: labels were up to a metre too near). What is lost within the next
            # metre and a half counts together: two steps of three metres are a fall too
            after = [at(s + k * STEP) for k in range(int(1.5 / STEP) + 1)]
            if here - min(v for v in after if not math.isnan(v)) >= DROP:
                return "edge", float(s)
        here = h
    return "open", 0.0


def steep(high) -> int:
    """How many places have ground DROP metres lower within two metres: flat land is passed over quickly."""
    low = np.where(np.isnan(high), np.inf, high)
    for axis in (0, 1):
        low = np.min([np.roll(low, k, axis) for k in range(-2, 3)], axis=0)
    return int((high - low >= DROP)[3:-3, 3:-3].sum())


def room(high, x: float, z: float, yaw: float, down: float, back: float = BACK) -> bool:
    """Is there room for the camera behind her? If not, the picture shows only her back: such places are left out, in training and in the test."""
    n, here = high.shape[0], high[math.floor(z + 0.5), math.floor(x + 0.5)]
    for s in np.arange(0.5, back + 0.01, STEP):
        i, j = math.floor(x + math.sin(yaw) * s + 0.5), math.floor(z - math.cos(yaw) * s + 0.5)  # fmt: skip
        if not (0 <= i < n and 0 <= j < n) or math.isnan(high[j, i]):
            return False
        if high[j, i] > here + 1.2 + s * math.tan(
            down
        ):  # 1.5 is the height of her eyes
            return False
    return True


def views(high, dice, each: int) -> list:
    """``each`` places with an edge ahead or beside, and as many without: (x, z, yaw, [three ways], camera down)."""
    n, with_, without = high.shape[0], [], []
    for _ in range(20000):
        x, z = (int(v) for v in dice.integers(12, n - 12, 2))
        if math.isnan(high[z, x]) or len(without) >= each and len(with_) >= each:
            if len(without) >= each and len(with_) >= each:
                break
            continue
        yaw = float(dice.uniform(0, 2 * math.pi))
        down = round(float(dice.uniform(*DOWN)), 3)
        if not room(high, x, z, yaw, down):
            continue
        # the yaw grows to the left: 45 degrees to the right is yaw - 45
        got = [edge(high, x, z, yaw - math.radians(w)) for w in WAYS]
        if any(k == "unknown" for k, _ in got):
            continue
        pile = with_ if any(k == "edge" for k, _ in got) else without
        if len(pile) < each and not any(abs(x - q[0]) + abs(z - q[1]) < 2 for q in pile):  # fmt: skip
            pile.append((x, z, yaw, got, down))
    return with_ + without


def main() -> None:
    from game import Game

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--display", default=":83")
    ap.add_argument("--places", type=int, default=2)
    ap.add_argument("--each", type=int, default=40)
    a = ap.parse_args()
    lo, hi = map(int, (a.seeds + "-" + a.seeds).split("-")[:2])
    for seed in range(lo, hi + 1):
        out = Path(a.out) / str(seed)
        if (out / "done.json").exists():
            continue
        if out.exists():
            raise SystemExit(f"{out} is half finished: look why, then remove it")
        out.mkdir(parents=True)
        t, dice, rows, left = time.time(), np.random.default_rng(seed), [], a.places
        with tempfile.TemporaryDirectory(prefix="edges-") as tmp:
            with Game(tmp, seed, display=a.display, port=30000 + int(a.display[1:])) as g:  # fmt: skip
                g.cmd("hold", item="")
                behind = False
                for _ in range(14):
                    if not left:
                        break
                    cx, cz = (int(v) for v in dice.integers(-900, 900, 2))
                    h = np.array(g.cmd("surface", x=cx, z=cz, r=R, timeout=150)["heights"], float)  # fmt: skip
                    high = h.reshape(2 * R + 1, 2 * R + 1)
                    water = high == -1004
                    high = np.where(high < -900, np.nan, high)
                    land = np.where(water, 0.0, high)  # the sea lies at about 0
                    if steep(land) < 40:
                        continue
                    todo = views(land, dice, a.each)
                    if sum(any(k == "edge" for k, _ in v[3]) for v in todo) < 5:
                        continue  # flat land
                    left -= 1
                    # kept, so that labels can be checked or made again without the game
                    np.savez_compressed(
                        out / f"ground_{left}.npz",
                        high=high.astype(np.float32),
                        water=water,
                    )
                    for x, z, yaw, got, down in todo:
                        if water[z, x]:
                            continue
                        if not g.cmd("place", x=cx - R + x, y=float(high[z, x]) + 0.51, z=cz - R + z, yaw=yaw, pitch=down)["ok"]:  # fmt: skip
                            continue
                        g.cmd("time", tod=float(dice.uniform(0.3, 0.7)))
                        time.sleep(1.5 if not rows or rows[-1]["place"] != left else 0.45)  # fmt: skip
                        s = g.cmd("state")
                        if abs(s["y"] - high[z, x] - 0.5) > 0.6:
                            continue  # slid or fell
                        if not behind:  # the camera key, once, and it must have worked
                            own = g.shot().astype(float)
                            g.focus()
                            g.tap("c")
                            time.sleep(0.5)
                            if np.abs(g.shot() - own).mean() < 4:
                                raise SystemExit("the camera did not go behind her")
                            behind = True
                        shot = g.shot()[..., ::-1]
                        for _ in range(
                            6
                        ):  # the land there is still being drawn: one plain colour
                            if shot[: shot.shape[0] * 3 // 4].std() >= 18:
                                break
                            time.sleep(0.5)
                            shot = g.shot()[..., ::-1]
                        else:
                            continue
                        name = f"{len(rows):04d}.jpg"
                        cv2.imwrite(str(out / name), cv2.resize(shot, (320, 180), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 92])  # fmt: skip
                        rows.append(
                            {
                                "file": name,
                                "place": left,
                                "x": x,
                                "z": z,
                                "yaw": round(yaw, 4),
                                "down": down,
                                "ways": got,
                            }
                        )
        (out / "views.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        n = {"world": seed, "pictures": len(rows), "edges": sum(k == "edge" for r in rows for k, _ in r["ways"]), "seconds": round(time.time() - t)}  # fmt: skip
        (out / "done.json").write_text(json.dumps(n))
        print(json.dumps(n), flush=True)


if __name__ == "__main__":
    main()
