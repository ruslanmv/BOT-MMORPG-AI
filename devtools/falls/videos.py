"""Find the falls in the night's private videos. Runs ON THE PC, sends nothing, deletes nothing; pictures stay there, ``count`` prints numbers only (rule: README.md).

    python devtools/falls/videos.py find  --weights falls.pt --videos F:/botmmo-recordings/genshin-videos --out .dev-data/falls/night
    python devtools/falls/videos.py sheet --out .dev-data/falls/night                 # numbered strips, eight on a page, to look at
    python devtools/falls/videos.py mark  --out .dev-data/falls/night edge 3 7 12     # what they were; again for a correction
    python devtools/falls/videos.py count --out .dev-data/falls/night

``find`` can be stopped and started again: a finished video is not read twice. A strip shows 3, 2 and 1 seconds before, the start, the middle and the end.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "windows_pc")]  # fmt: skip
import falls as f  # noqa: E402
import gentle  # noqa: E402

KINDS = ("edge", "rock", "jump", "glide", "hit", "camera", "menu", "other")
# walked over an edge / let go of a rock or slid / a jump / gliding / thrown by an enemy / no fall: only the camera moved / menu, map, loading / anything else
VIDEO = {".mp4", ".mkv", ".mov", ".webm"}
W, H = f.SIZE


def small(video, hz: int = f.HZ * f.FAST, threads: int = 4) -> np.ndarray:
    """(N, 90, 160) grey, thirty a second."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-threads", str(threads), "-i", str(video), "-an",
           "-vf", f"fps={hz},scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"]  # fmt: skip
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw[: len(raw) // (W * H) * W * H], np.uint8).reshape(-1, H, W)


def strip(video, times) -> np.ndarray:
    """The six moments beside each other, 320 x 180 each; a moment outside the video stays black."""
    cap, out = cv2.VideoCapture(str(video)), []
    try:
        for t in times:
            ok = False
            if t >= 0:
                cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * t)
                ok, pic = cap.read()
            out.append(cv2.resize(pic, (320, 180), interpolation=cv2.INTER_AREA) if ok else np.zeros((180, 320, 3), np.uint8))  # fmt: skip
    finally:
        cap.release()
    return np.hstack(out)


def rows(out) -> list:
    p = Path(out) / "finds.jsonl"
    return [json.loads(v) for v in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []  # fmt: skip


def marks(out) -> dict:
    p = Path(out) / "marks.json"
    return json.loads(p.read_text()) if p.exists() else {}


def find(a) -> None:
    gentle.on_owner_pc("falls in the videos", 1, 1)
    m, d = f.load(a.weights)
    f.torch.set_num_threads(a.threads)
    cv2.setNumThreads(a.threads)
    out = Path(a.out)
    (out / "strips").mkdir(parents=True, exist_ok=True)
    log = out / "videos.jsonl"
    done = {json.loads(v)["video"] for v in log.read_text(encoding="utf-8").splitlines()} if log.exists() else set()  # fmt: skip
    files = sorted(p for p in Path(a.videos).rglob("*") if p.suffix.lower() in VIDEO)
    number = max((r["n"] for r in rows(out)), default=0)
    for p in files[: a.most or None]:
        name = p.relative_to(a.videos).as_posix()
        if name in done:
            continue
        try:
            pics = small(p, threads=a.threads)
        except subprocess.CalledProcessError:
            pics = np.zeros((0, H, W), np.uint8)
        new = []
        if len(pics) > 20:
            p1 = f.say(
                m, f.tens(f.movement(pics, np.arange(len(pics)) / f.HZ / f.FAST))
            )
            for x, y in f.finds(p1, d["limit"], d["long"]):
                number += 1
                t0, t1 = x / f.HZ, y / f.HZ
                pic = strip(p, (t0 - 3, t0 - 2, t0 - 1, t0, (t0 + t1) / 2, t1 + 0.2))
                cv2.imwrite(str(out / "strips" / f"{number:04d}.jpg"), pic)
                new.append({"n": number, "video": name, "from": t0, "to": t1, "sure": round(float(p1[x : y + 1].max()), 2)})  # fmt: skip
        with (out / "finds.jsonl").open("a", encoding="utf-8") as w:
            w.writelines(json.dumps(r) + "\n" for r in new)
        with log.open("a", encoding="utf-8") as w:
            w.write(json.dumps({"video": name, "seconds": len(pics) / f.HZ / f.FAST, "finds": len(new)}) + "\n")  # fmt: skip
        if gentle.os.name == "nt":
            gentle.rest()
        print(json.dumps({"finds": len(new), "minutes": round(len(pics) / f.HZ / f.FAST / 60, 1)}), flush=True)  # fmt: skip


def sheet(a, high: int = 8) -> None:
    have, todo = marks(a.out), [r for r in rows(a.out)]
    todo = [r for r in todo if str(r["n"]) not in have]
    for k in range(0, len(todo), high):
        page = []
        for r in todo[k : k + high]:
            pic = cv2.imread(str(Path(a.out) / "strips" / f"{r['n']:04d}.jpg"))
            cv2.putText(pic, f"{r['n']}", (6, 34), 0, 1.1, (0, 0, 0), 6)
            cv2.putText(pic, f"{r['n']}", (6, 34), 0, 1.1, (0, 255, 255), 2)
            page.append(pic)
        cv2.imwrite(str(Path(a.out) / f"page_{k // high + 1:02d}.jpg"), np.vstack(page))
    print(json.dumps({"to_mark": len(todo), "pages": -(-len(todo) // high), "words": KINDS}))  # fmt: skip


def mark(a) -> None:
    have, known = marks(a.out), {r["n"] for r in rows(a.out)}
    if not set(a.numbers) <= known:
        raise SystemExit(f"no such find: {sorted(set(a.numbers) - known)}")
    have |= {str(n): a.kind for n in a.numbers}
    (Path(a.out) / "marks.json").write_text(json.dumps(have, indent=0))
    count(a)


def count(a) -> None:
    log = Path(a.out) / "videos.jsonl"
    seen = [json.loads(v) for v in log.read_text(encoding="utf-8").splitlines()]
    have, all_ = marks(a.out), rows(a.out)
    print(json.dumps({"videos": len(seen), "hours": round(sum(v["seconds"] for v in seen) / 3600, 2), "unreadable": sum(v["seconds"] == 0 for v in seen),
                      "finds": len(all_), "marked": len(have), "were": dict(Counter(have.values()))}))  # fmt: skip


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    for name, do in (("find", find), ("sheet", sheet), ("mark", mark), ("count", count)):  # fmt: skip
        p = sub.add_parser(name)
        p.add_argument("--out", required=True)
        p.set_defaults(do=do)
        if name == "find":
            p.add_argument("--weights", required=True)
            p.add_argument("--videos", required=True)
            p.add_argument("--threads", type=int, default=4)
            p.add_argument("--most", type=int, default=0, help="only the first so many")
        if name == "mark":
            p.add_argument("kind", choices=KINDS)
            p.add_argument("numbers", type=int, nargs="+")
    a = ap.parse_args(argv)
    if ".dev-data" not in Path(a.out).resolve().parts:
        raise SystemExit("private pictures: --out must lie under .dev-data")
    a.do(a)


if __name__ == "__main__":
    main()
