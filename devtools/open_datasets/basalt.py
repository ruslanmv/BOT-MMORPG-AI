"""Fetch free Minecraft recordings (MineRL BASALT, MIT) one by one and keep only small pictures with the keys. The video is deleted at once.

    python devtools/open_datasets/basalt.py --out .dev-data/open_datasets/basalt-cave --megabytes 5000

A picture row says what the person did right after it: how far they turned in the next second (degrees, + = right), jump, walking.
Everybody's sessions are taken in turn, so few long players do not decide. Stops before the disk is full. Plan: PLAN.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

import cv2

LIST = "https://raw.githubusercontent.com/minerllabs/basalt-benchmark/main/scripts/filelists/{}_urls.txt"
HOST = "https://openaipublic.blob.core.windows.net/minecraft-rl/"
FPS, EVERY, AHEAD = 20, 10, 20  # recorded pictures a second; one picture kept every half second; looks one second ahead
DEGREES = 360 / 2400  # a mouse count in these recordings
SIZE = (320, 180)
FREE_GB = 3.0  # never fill the disk further than this


def names(url: str) -> tuple:
    """(player, session, file name) of ".../Player162-f153ac423f61-20220712-155812.mp4"."""
    stem = url.rsplit("/", 1)[1].rsplit(".", 1)[0]
    part = stem.split("-")
    return part[0], "-".join(part[:2]), stem


def in_turn(urls) -> list:
    """One recording of every session, then a second one of each, and so on; the order depends only on the names."""
    mark = lambda u: hashlib.sha256(u.encode()).hexdigest()  # noqa: E731
    groups = defaultdict(list)
    for u in sorted(urls, key=mark):
        groups[names(u)[1]].append(u)
    out, k = [], 0
    while any(len(g) > k for g in groups.values()):
        out += [g[k] for _, g in sorted(groups.items()) if len(g) > k]
        k += 1
    return out


def rows(steps: list, pictures: int) -> list:
    """Which pictures are kept, and what the person did right after each. Menus, and what leads into one, are left out."""
    out = []
    for i in range(0, min(pictures, len(steps)) - AHEAD, EVERY):
        after = steps[i : i + AHEAD]
        if any(s["isGuiOpen"] for s in after):
            continue
        keys = [set(s["keyboard"]["keys"]) for s in after]
        share = lambda k: sum(f"key.keyboard.{k}" in q for q in keys) / AHEAD  # noqa: E731
        out.append({"i": i, "turn": round(sum(s["mouse"]["dx"] for s in after) * DEGREES, 1), "walk": round(share("w"), 2),
                    "jump": round(share("space"), 2), "left": round(share("a"), 2), "right": round(share("d"), 2), "back": round(share("s"), 2)})  # fmt: skip
    return out


def one(url: str, out: Path) -> tuple:
    """(megabytes fetched, pictures kept). A finished recording has its rows.jsonl; it is written last."""
    player, session, stem = names(url)
    home = out / stem
    if (home / "rows.jsonl").exists():
        return 0.0, 0
    home.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="basalt-") as tmp:
        video, keys = Path(tmp) / "v.mp4", Path(tmp) / "k.jsonl"
        for src, to in ((url, video), (url[:-4] + ".jsonl", keys)):
            with urllib.request.urlopen(src, timeout=60) as r, open(to, "wb") as f:
                shutil.copyfileobj(r, f)
        mb = (video.stat().st_size + keys.stat().st_size) / 1e6
        steps = [json.loads(x) for x in keys.read_text(encoding="utf-8").splitlines() if x.strip()]  # fmt: skip
        cap = cv2.VideoCapture(str(video))
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        want = {r["i"]: r for r in rows(steps, frames)}
        kept, i = [], 0
        while cap.grab():
            if i in want:
                ok, im = cap.retrieve()
                if ok:
                    name = f"{i:06d}.jpg"
                    cv2.imwrite(str(home / name), cv2.resize(im, SIZE, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])  # fmt: skip
                    kept.append({"picture": name, "player": player, "session": session, **want[i]})  # fmt: skip
            i += 1
        cap.release()
    (home / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in kept))
    return mb, len(kept)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--task", default="FindCave", choices=["FindCave", "MakeWaterfall", "CreateVillageAnimalPen", "BuildVillageHouse"])  # fmt: skip
    ap.add_argument("--megabytes", type=float, default=5000, help="to fetch in all; most of it is deleted again")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    out = Path(a.out)
    if ".dev-data" not in out.resolve().parts:
        raise SystemExit("recordings never go into Git: the folder must be under .dev-data")
    out.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(LIST.format(a.task), timeout=60) as r:
        urls = [u.strip() for u in r.read().decode().splitlines()]
    todo = iter(in_turn([u for u in urls if u.startswith(HOST) and u.endswith(".mp4")]))
    log = out / "fetched.json"
    done = json.loads(log.read_text()) if log.exists() else {"task": a.task, "licence": "MIT, MineRL Labs / OpenAI", "megabytes": 0.0, "pictures": 0, "recordings": 0, "failed": 0}  # fmt: skip
    lock = Lock()

    def work():
        while True:
            with lock:
                if done["megabytes"] >= a.megabytes or shutil.disk_usage(out).free < FREE_GB * 1e9:  # fmt: skip
                    return
                url = next(todo, None)
            if url is None:
                return
            try:
                mb, n = one(url, out)
            except Exception as e:  # one broken recording must not end the night
                mb, n = 0.0, None
                print(json.dumps({"failed": names(url)[2], "why": str(e)[:120]}), flush=True)  # fmt: skip
            with lock:
                done["megabytes"] = round(done["megabytes"] + mb, 1)
                done["pictures"] += n or 0
                done["recordings"] += bool(n)
                done["failed"] += n is None
                log.write_text(json.dumps(done))
                if done["failed"] > 20:
                    return

    with ThreadPoolExecutor(a.workers) as pool:
        for f in [pool.submit(work) for _ in range(a.workers)]:
            f.result()
    print(json.dumps(done))


if __name__ == "__main__":
    main()
