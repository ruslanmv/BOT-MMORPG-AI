"""How are the roads on the small map, and does she get stuck less on them? From finished runs, numbers only: no picture, no place, no name leaves the PC. Sends nothing to the game.

    python devtools/roads_first/measure.py FOLDER_WITH_RUNS --since 1228010000 --out roads.jsonl

A run needs steps.jsonl and its recording folder (small maps, five a second). One line a run, then the sum on the screen.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_map"))
import explore_live as ex  # noqa: E402
import recording  # noqa: E402

NEAR = (
    "on or beside",
    "near",
    "in sight",
    "none",
)  # nearest road pixel: up to 14, up to 28, up to 80 map pixels, no road
YY, XX = np.mgrid[-96:96, -96:96] + 0.5
RAD = np.hypot(XX, YY)


def road(crop) -> dict:
    """The road pieces of one small map: distance of the nearest one, and length, width and straightness of the longest."""
    way, water = ex.colours(crop)
    mask = cv2.dilate((way & ~water).astype(np.uint8), np.ones((3, 3), np.uint8))
    seen = mask & (RAD >= 17)
    # her own arrow lies on the road and cuts it in two: joined again when road touches the arrow on two sides
    ring = np.argwhere(seen & (RAD < 21))
    if len(ring) and np.hypot(*(ring[None] - ring[:, None]).transpose(2, 0, 1)).max() > 25:  # fmt: skip
        a, b = max(((p, q) for p in ring for q in ring), key=lambda t: np.hypot(*(t[0] - t[1])))  # fmt: skip
        cv2.line(mask, tuple(map(int, a[::-1])), tuple(map(int, b[::-1])), 1, 5)
    n, label, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    big = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= 40]
    if not big:
        return {"near": None}
    keep = np.isin(label, big)
    i = max(big, key=lambda k: stats[k, cv2.CC_STAT_AREA])
    area = int(stats[i, cv2.CC_STAT_AREA])
    a, b, length = _ends(label == i)
    return {"near": float(RAD[keep].min()), "length": length, "wide": area / max(length, 1), "straight": float(np.hypot(*np.subtract(a, b))) / max(length, 1), "pieces": len(big)}  # fmt: skip


def _far(mask, start):
    """The pixel of the piece with the longest way from ``start`` inside it, and that way in pixels."""
    seen, edge, steps = np.zeros_like(mask), np.zeros_like(mask), 0
    edge[start] = seen[start] = 1
    last, cross = edge, cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    square = np.ones((3, 3), np.uint8)
    while edge.any():
        last = edge
        # cross and square in turn: about the true length also on a slant
        grown = cv2.dilate(edge, cross if steps % 2 else square) & mask & ~seen
        seen |= grown
        edge, steps = grown, steps + 1
    y, x = np.argwhere(last)[0]
    return (int(y), int(x)), steps - 1


def _ends(piece):
    m = piece.astype(np.uint8)
    y, x = np.argwhere(m)[0]
    a, _ = _far(m, (int(y), int(x)))
    b, n = _far(m, a)
    return a, b, n


def lag(looks, rows) -> tuple:
    """Seconds between the clock of the recording and the clock of the run, from the camera direction both have: (seconds, share that fits).
    (None, share) when it can't be told. A camera that hardly turns fits at every offset, that is no proof (2026-12-28)."""
    ts = np.array([t for t, _ in looks])
    heads = np.array([-1.0 if c is None else float(ex.heading(c)) for _, c in looks])
    offs, fit = np.arange(-1.0, 12.1, 0.2), []
    for d in offs:
        hit = []
        for r in rows:
            k = int(np.argmin(np.abs(ts - (r["t"] + d))))
            if heads[k] >= 0 and abs(ts[k] - r["t"] - d) < 0.3:
                hit.append(abs((heads[k] - r["camera"] + 180) % 360 - 180) <= 10)
        fit.append(float(np.mean(hit)) if len(hit) >= 20 else 0.0)
    fit = np.array(fit)
    top = fit.max()
    best = offs[fit >= top - 0.03]
    middle = float(best.mean())
    rest = fit[np.abs(offs - middle) > 2.0]
    sure = top >= 0.5 and best.max() - best.min() <= 2.0 and rest.max() <= top - 0.15
    return (round(middle, 1) if sure else None), round(float(top), 2)


def one(folder: Path) -> dict | None:
    rows = []
    for line in (folder / "steps.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    rows = [r for r in rows if "at" in r and "squares" in r and "camera" in r]
    if len(rows) < 30 or not (folder / "recording" / "manifest.json").exists():
        return None
    looks = [(f.t, f.map) for f in recording.frames(folder / "recording")]
    d, sure = lag(looks, rows)
    out = {"run": folder.name.split("-")[-1], "clock": d, "clock_sure": sure}
    if d is None:
        return out
    ts = np.array([t for t, _ in looks])

    def crop(t):
        k = int(np.argmin(np.abs(ts - (t + d))))
        return looks[k][1] if abs(ts[k] - t - d) < 0.5 else None

    def where(c):
        near = road(c)["near"]
        return 3 if near is None else 0 if near <= 14 else 1 if near <= 28 else 2

    seconds, squares, climbs = [0.0] * 4, [0] * 4, [0] * 4
    shapes, been, new_end = [], [], 0
    for r, after in zip(rows, rows[1:] + [None]):
        c = crop(r["t"])
        been.append(r["at"])
        if c is None:
            continue
        s = road(c)
        k = 3 if s["near"] is None else 0 if s["near"] <= 14 else 1 if s["near"] <= 28 else 2  # fmt: skip
        if after is not None and after["t"] - r["t"] < 3:
            seconds[k] += after["t"] - r["t"]
            squares[k] += max(0, after["squares"] - r["squares"])
        if s["near"] is not None:
            shapes.append(s)
            new_end += ex.road_step(c, r["at"], been) is not None
    for p in folder.glob("not_walking_*.jpg"):
        if p.stem.split("_")[2].isdigit():
            c = crop(
                int(p.stem.split("_")[2]) - 1.0
            )  # a second before: where she came from
            if c is not None:
                climbs[where(c)] += 1

    def q(k):
        v = [s[k] for s in shapes]
        return [round(float(x), 2) for x in np.percentile(v, (10, 50, 90))] if v else None  # fmt: skip

    looked = sum(seconds) and len(rows)
    return out | {"looks": looked, "with_road": len(shapes), "unknown_end": new_end, "length": q("length"), "wide": q("wide"), "straight": q("straight"), "pieces": q("pieces"),
                  "seconds": [round(v, 1) for v in seconds], "new_squares": squares, "climbs": climbs}  # fmt: skip


def total(rows) -> None:
    ok = [r for r in rows if r["clock"] is not None]
    print(f"{len(rows)} runs, {len(rows) - len(ok)} left out because the clocks could not be matched")  # fmt: skip
    if not ok:
        return
    n = sum(r["looks"] for r in ok)
    print(f"a road in sight in {sum(r['with_road'] for r in ok)} of {n} looks, with an end she has not been to in this run in {sum(r['unknown_end'] for r in ok)}")  # fmt: skip
    for k in ("length", "wide", "straight", "pieces"):
        m = [r[k] for r in ok if r[k]]
        if m:
            print(f"{k:9} usual low, middle, high: {np.round(np.median(m, 0), 2).tolist()}")  # fmt: skip
    for i, name in enumerate(NEAR):
        m = sum(r["seconds"][i] for r in ok) / 60
        if m > 0:
            print(f"road {name:12} {m:6.1f} min, new squares a minute {sum(r['new_squares'][i] for r in ok) / m:5.1f}, climbs a minute {sum(r['climbs'][i] for r in ok) / m:5.2f}")  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--since", default="", help="only runs whose number is not smaller")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    rows = []
    for p in sorted(a.folder.glob("*/steps.jsonl")):
        if p.parent.name.split("-")[-1] >= a.since and (r := one(p.parent)):
            rows.append(r)
            print(json.dumps(r), flush=True)
    a.out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    total(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
