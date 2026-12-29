"""Real edges for the cliff eyes: the pictures before a real fall, and pictures she walked on from. Runs ON THE PC after ``videos.py`` and the marking; sends nothing.

    python devtools/falls/lessons.py make  --night .dev-data/falls/night --videos F:/... --out .dev-data/falls/lessons
    python devtools/falls/lessons.py check --out .dev-data/falls/lessons --weights edge_eyes.pt     # how well do these eyes see the real edges?

"edge ahead": 0.4 to 2.5 s before a fall that somebody marked as ``edge`` (walked over one). Before a fall marked otherwise nothing is learned.
"free ahead": she moves on for the next four seconds and nothing like a fall comes, and none came in the ten seconds before.
Only the way ahead is known, and only when she walks where the camera looks; that is why somebody looks at the pictures (``sheet``) before they are used.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc"), str(HERE.parent / "edge_eyes")]  # fmt: skip
import gentle  # noqa: E402
import videos as v  # noqa: E402

BEFORE = (2.5, 2.0, 1.5, 1.1, 0.7, 0.4)
AHEAD, AFTER, APART = 4.0, 10.0, 12.0  # seconds
WIDE = 640


def moments(finds: list, marks: dict, seconds: float, moving=lambda t: True) -> list:
    """[(second, "edge" | "free", number of the fall or None, seconds until it)] for one video."""
    out = []
    for r in finds:
        if marks.get(str(r["n"])) != "edge":
            continue
        for b in BEFORE:
            t = r["from"] - b
            # not in the middle of the fall before
            if t >= 0 and not any(q["from"] - 0.3 <= t <= q["to"] + 0.5 for q in finds if q is not r):  # fmt: skip
                out.append((round(t, 2), "edge", r["n"], b))
    t = 3.0
    while t + AHEAD < seconds:
        near = any(q["from"] - AHEAD <= t <= q["to"] + AFTER for q in finds)
        if not near and moving(t):
            out.append((round(t, 2), "free", None, None))
            t += APART
        else:
            t += 1.0
    return out


def moves(pics, hz: int = v.f.HZ * v.f.FAST):
    """Is she getting on? Standing, a menu or the map: little moves, or everything at once."""
    move = v.f.tens(v.f.movement(pics, np.arange(len(pics)) / hz))[:, : 2 * v.f.TILES]
    much = np.abs(move).mean(1)

    def moving(t: float) -> bool:
        part = much[int(t * v.f.HZ) : int((t + AHEAD) * v.f.HZ)]
        return len(part) > 0 and float((part > 0.03).mean()) > 0.7

    return moving


def make(a) -> None:
    if gentle.os.name == "nt":
        gentle.begin("pictures before the falls")
    cv2.setNumThreads(4)
    out = Path(a.out)
    (out / "pictures").mkdir(parents=True, exist_ok=True)
    marks, finds = v.marks(a.night), v.rows(a.night)
    left = [r["n"] for r in finds if str(r["n"]) not in marks]
    if left:
        raise SystemExit(f"{len(left)} finds are not marked yet: an unknown fall must not become 'free'")  # fmt: skip
    seen = [json.loads(q) for q in (Path(a.night) / "videos.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    rows = []
    for k, clip in enumerate(seen):
        mine = [r for r in finds if r["video"] == clip["video"]]
        if not clip["seconds"]:
            continue
        path = Path(a.videos) / clip["video"]
        todo = moments(mine, marks, clip["seconds"], moves(v.small(path)))
        cap = cv2.VideoCapture(str(path))
        for t, what, n, b in todo:
            cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * t)
            ok, pic = cap.read()
            if not ok:
                continue
            name = f"{k:03d}_{int(100 * t):06d}.jpg"
            pic = cv2.resize(pic, (WIDE, WIDE * pic.shape[0] // pic.shape[1]), interpolation=cv2.INTER_AREA)  # fmt: skip
            cv2.imwrite(
                str(out / "pictures" / name), pic, [cv2.IMWRITE_JPEG_QUALITY, 92]
            )
            rows.append({"file": name, "video": k, "what": what, "fall": n, "before_s": b})  # fmt: skip
        cap.release()
        if gentle.os.name == "nt":
            gentle.rest()
    (out / "lessons.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")  # fmt: skip
    print(json.dumps(sums(rows)))


def sums(rows) -> dict:
    edge = [r for r in rows if r["what"] == "edge"]
    return {"falls": len({r["fall"] for r in edge}), "videos_with_a_fall": len({r["video"] for r in edge}), "edge_pictures": len(edge), "free_pictures": len(rows) - len(edge), "videos": len({r["video"] for r in rows})}  # fmt: skip


def verdict(rows, p, limit: float) -> dict:
    """Numbers only. A fall counts as warned when a picture at least 0.7 s before it was called an edge; better than chance: ``auc``."""
    p, edge = np.asarray(p), np.array([r["what"] == "edge" for r in rows])
    falls = sorted({r["fall"] for r in rows if r["what"] == "edge"})
    warned = [any(r["fall"] == n and r["before_s"] >= 0.7 and q >= limit for r, q in zip(rows, p)) for n in falls]  # fmt: skip
    by = {b: round(float(np.mean([q >= limit for r, q in zip(rows, p) if r["before_s"] == b])), 3) for b in BEFORE if any(r["before_s"] == b for r in rows)}  # fmt: skip
    auc = None
    if edge.any() and (~edge).any():
        x, y = p[edge][:, None], p[~edge][None]
        auc = round(float((x > y).mean() + 0.5 * (x == y).mean()), 3)
    return {"falls": len(falls), "warned": round(float(np.mean(warned)), 3) if falls else None, "edge_called_at_s_before": by, "false_alarms": round(float((p[~edge] >= limit).mean()), 3) if (~edge).any() else None, "auc": auc, "limit": round(limit, 3)}  # fmt: skip


def check(a) -> None:
    import edge_net as en
    import torch

    if gentle.os.name == "nt":
        gentle.begin("edge eyes on real falls")
    torch.set_num_threads(4)
    rows = [json.loads(q) for q in (Path(a.out) / "lessons.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    x = [cv2.resize(cv2.imread(str(Path(a.out) / "pictures" / r["file"])), (en.WIDE, en.WIDE * 9 // 16), interpolation=cv2.INTER_AREA)[..., ::-1].transpose(2, 0, 1) for r in rows]  # fmt: skip
    net, d = en.load(a.weights)
    p = en.judge(net, torch.from_numpy(np.array(x)))[:, 1]
    print(json.dumps(verdict(rows, p, d["limit"])))


def sheet(a) -> None:
    """Pages of 24: which picture is not what it says (she walks another way than the camera looks, a menu)? Delete those lines' pictures by ``drop``."""
    rows = [json.loads(q) for q in (Path(a.out) / "lessons.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    for k in range(0, len(rows), 24):
        page = np.zeros((6 * 180, 4 * 320, 3), np.uint8)
        for i, r in enumerate(rows[k : k + 24]):
            pic = cv2.resize(cv2.imread(str(Path(a.out) / "pictures" / r["file"])), (320, 180))  # fmt: skip
            red = (60, 60, 255) if r["what"] == "edge" else (90, 230, 90)
            cv2.putText(pic, f"{k + i} {r['what']} {r['before_s'] or ''}", (6, 24), 0, 0.7, (0, 0, 0), 4)  # fmt: skip
            cv2.putText(pic, f"{k + i} {r['what']} {r['before_s'] or ''}", (6, 24), 0, 0.7, red, 2)  # fmt: skip
            page[i // 4 * 180 :, i % 4 * 320 :][:180, :320] = pic
        cv2.imwrite(str(Path(a.out) / f"page_{k // 24 + 1:02d}.jpg"), page)
    print(json.dumps(sums(rows)))


def drop(a) -> None:
    p = Path(a.out) / "lessons.jsonl"
    rows = [json.loads(q) for q in p.read_text(encoding="utf-8").splitlines()]
    bad = {rows[n]["file"] for n in a.numbers}
    (Path(a.out) / "dropped.json").write_text(json.dumps(sorted(bad)))
    rows = [r for r in rows if r["file"] not in bad]
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(json.dumps(sums(rows)))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    for name, do in (("make", make), ("sheet", sheet), ("drop", drop), ("check", check)):  # fmt: skip
        p = sub.add_parser(name)
        p.add_argument("--out", required=True)
        p.set_defaults(do=do)
        if name == "make":
            p.add_argument("--night", required=True)
            p.add_argument("--videos", required=True)
        if name == "check":
            p.add_argument("--weights", required=True)
        if name == "drop":
            p.add_argument("numbers", type=int, nargs="+", help="all in one go: the numbers change afterwards")  # fmt: skip
    a = ap.parse_args(argv)
    if ".dev-data" not in Path(a.out).resolve().parts:
        raise SystemExit("private pictures: --out must lie under .dev-data")
    a.do(a)


if __name__ == "__main__":
    main()
