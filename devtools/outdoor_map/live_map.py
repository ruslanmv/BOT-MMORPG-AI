"""Build the route map from live recordings and draw it: the minimap pieces stitched where the mapper placed them,
the route on top. Stays on this PC.

    python devtools/outdoor_map/live_map.py <recording folder> [<recording folder> ...] --out <folder>

Each recording is its own segment (a new start: never joined by a line). The border of a real minimap is not the bright
ring of the made-up area, so "readable" uses the border brightness measured in the recording itself.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import calibrate  # noqa: E402
import mapper as mp  # noqa: E402
import recording  # noqa: E402


def frames_of(folders):
    out = []
    for seg, f in enumerate(folders):
        for fr in recording.frames(f):
            fr.segment = seg * 1000 + fr.segment
            fr.t += seg * 100000.0
            out.append(fr)
    return out


def border(frames) -> float:
    vals = [np.median(calibrate._ring(cv2.cvtColor(f.map, cv2.COLOR_BGR2GRAY), 96, 96, calibrate.RING)) for f in frames if f.map is not None]  # fmt: skip
    return float(np.median(vals))


def picture(frames, log, m: mp.RouteMap, scale=2):
    pts = np.array([p[:2] for p in log if p is not None])
    lo, hi = pts.min(0) - 100, pts.max(0) + 100
    size = ((hi - lo) * scale).astype(int)
    canvas = np.zeros((size[1], size[0], 3), np.float32)
    weight = np.zeros(canvas.shape[:2], np.float32)
    disc = np.zeros((calibrate.CROP, calibrate.CROP), np.float32)
    cv2.circle(disc, (96, 96), 70, 1.0, -1)
    disc = cv2.GaussianBlur(disc, (21, 21), 0)
    for f, p in zip(frames, log):
        if p is None or f.map is None:
            continue
        tile = cv2.resize(f.map, None, fx=scale, fy=scale).astype(np.float32)
        wgt = cv2.resize(disc, None, fx=scale, fy=scale)
        x0, y0 = ((np.array(p[:2]) - lo) * scale - calibrate.CROP * scale / 2).astype(
            int
        )
        y1, x1 = y0 + tile.shape[0], x0 + tile.shape[1]
        if x0 < 0 or y0 < 0 or x1 > canvas.shape[1] or y1 > canvas.shape[0]:
            continue
        canvas[y0:y1, x0:x1] += tile * wgt[..., None]
        weight[y0:y1, x0:x1] += wgt
    im = (canvas / np.maximum(weight, 1e-3)[..., None]).astype(np.uint8)
    for a, b in m.edges:
        pa, pb = (
            ((np.array(m.nodes[a][:2]) - lo) * scale).astype(int),
            ((np.array(m.nodes[b][:2]) - lo) * scale).astype(int),
        )
        cv2.line(im, tuple(pa), tuple(pb), (40, 40, 240), 3)
    for x, y, _ in m.nodes:
        cv2.circle(
            im,
            tuple(((np.array([x, y]) - lo) * scale).astype(int)),
            4,
            (255, 255, 255),
            -1,
        )
    return im


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    frames = frames_of(a.folders)
    s = replace(mp.Settings(), ring=border(frames))
    m, log = mp.build(
        frames, {"marks": [], "levels": [{"t": 0.0, "level": "ground"}]}, s
    )
    a.out.mkdir(parents=True, exist_ok=True)
    m.save(a.out / "map.npz")
    cv2.imwrite(str(a.out / "map.png"), picture(frames, log, m))
    placed = sum(p is not None for p in log)
    print(json.dumps({"pictures": len(frames), "placed": placed, "tiles": len(m.tiles), "points": len(m.nodes), "links": len(m.edges),
                      "border": round(s.ring, 1), "map": str(a.out / "map.png")}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
