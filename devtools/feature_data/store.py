"""One dataset per game and skill, the same folders on a drive and on a private Hugging Face dataset. Design: docs/feature-datasets.md.

    S="python devtools/feature_data/store.py"
    $S build  --runs FOLDER --store E:/ai-data --game luanti --skill way-open --test 71005,71006 --rights free
    $S verify --store E:/ai-data --game luanti --skill way-open
    $S sheet  --store ... --out sheet.jpg        # look at it before anything leaves the PC
    $S put    --store ... [--looked-at 100]      # to the private dataset; refuses a public one, and too much for the free room
    $S get    --store /other/place --game ... --skill ... [--version 1]
    $S unpack --store ... --part train --out FOLDER   # back to tries.jsonl + pictures: every trainer we have reads it

A version is never changed: other pictures make a new one. ``test`` pictures are unpacked only when somebody asks for exactly them.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import sys
import tarfile
import tempfile
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

REPO = "ruslanmv/bot-mmorpg-ai-skills"
# Private room of the whole account: 100 GB free, 1 TB with PRO, and above that PRO is charged (read 2026-12-28). We stop far below.
ROOM = {"free": 80 * 1000**3, "pro": 700 * 1000**3}
SHARD = 500 * 1000**2
KEEP = ("label", "rel", "t", "after_s", "at", "place", "run", "area")  # nothing else of a row leaves
# parts of the picture painted black, as shares of width and height: the player's number, the chat, the names of the party
BLACK = {"genshin": [(0.80, 0.955, 1, 1), (0, 0.90, 0.32, 1), (0.84, 0.20, 1, 0.66)]}
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,40}")


def sha256(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def home(store, game: str, skill: str) -> Path:
    if not (NAME.fullmatch(game) and NAME.fullmatch(skill)):
        raise SystemExit("game and skill: small letters, numbers and - only")
    return Path(store) / game / skill


def versions(where: Path) -> list:
    return sorted(int(p.parent.name[1:]) for p in where.glob("v*/manifest.json") if p.parent.name[1:].isdigit())  # fmt: skip


def rows_of(runs, areas=None) -> list:
    """Every labelled picture under ``runs`` with its run and its area, as outdoor_obstacles/genshin_train.py sees them."""
    out = []
    for f in sorted(Path(runs).rglob("tries.jsonl")):
        run = f.parent.parent.name if f.parent.name == "tries" else f.parent.name
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            area = f"area{areas[run]}" if areas and run in areas else r["place"].rsplit(":", 1)[0]  # fmt: skip
            out.append(r | {"run": run, "area": area, "path": f.parent / r["file"]})
    return out


def picture(path, black=()) -> bytes:
    im = cv2.imread(str(path))
    if im is None:
        raise SystemExit(f"broken picture: {path}")
    if not black:
        return Path(path).read_bytes()
    h, w = im.shape[:2]
    for x0, y0, x1, y1 in black:
        im[int(y0 * h) : math.ceil(y1 * h), int(x0 * w) : math.ceil(x1 * w)] = 0
    return cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()  # also without the file's own notes


def _add(tar, name: str, data: bytes) -> None:
    t = tarfile.TarInfo(name)
    t.size = len(data)  # no time and no user in it: the same pictures always give the same file
    tar.addfile(t, io.BytesIO(data))


def build(runs, store, game, skill, test, rights, areas=None, black=None, question="") -> dict:  # fmt: skip
    where, rows = home(store, game, skill), rows_of(runs, areas)
    test = {str(t) for t in test}
    if not rows:
        raise SystemExit(f"no tries.jsonl under {runs}")
    known = {r["area"] for r in rows}
    if not test or test - known or not known - test:
        raise SystemExit(f"test areas must be some, not all, of: {sorted(known)}")
    old = versions(where)
    if old:  # what was test once is never trained on, in no later version
        before = json.loads((where / f"v{old[-1]}" / "manifest.json").read_text())
        if set(before["test_areas"]) - test:
            raise SystemExit(f"these were test areas before and must stay: {sorted(set(before['test_areas']) - test)}")  # fmt: skip
        if known & set(before["train_areas"]) & test:
            raise SystemExit("an area that was trained on cannot become a test")
    black = BLACK.get(game, []) if black is None else black
    if rights != "free" and not black:
        raise SystemExit("a commercial game needs its private places painted black: add them to BLACK or give --black")  # fmt: skip
    n = (old[-1] if old else 0) + 1
    where.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=where, prefix=".making-") as tmp:
        new, files, counts = Path(tmp) / "v", {}, {}
        for part in ("train", "test"):
            mine = [r for r in rows if (r["area"] in test) == (part == "test")]
            counts[part] = dict(Counter(r["label"] for r in mine))
            (new / part).mkdir(parents=True)
            tar, size, shard = None, 0, 0
            for i, r in enumerate(mine):
                data = picture(r["path"], black)
                if tar is None or size + len(data) > SHARD:
                    if tar:
                        tar.close()
                    name = f"{part}/{shard:03d}.tar"
                    tar, size, shard = tarfile.open(new / name, "w"), 0, shard + 1
                    files[name] = None
                _add(tar, f"{i:07d}.jpg", data)
                _add(tar, f"{i:07d}.json", json.dumps({k: r[k] for k in KEEP if k in r}, sort_keys=True).encode())  # fmt: skip
                size += len(data) + 2048
            tar.close()
        files = {f: {"sha256": sha256(new / f), "bytes": (new / f).stat().st_size} for f in files}  # fmt: skip
        m = {"schema": "skill-dataset.v1", "game": game, "skill": skill, "version": n, "rights": rights, "counts": counts, "files": files, "black": [list(b) for b in black],
             "test_areas": sorted(test), "train_areas": sorted(known - test), "runs": sorted({r["run"] for r in rows}), "made": time.strftime("%Y-%m-%d")}  # fmt: skip
        if old and before["files"] == files:
            return before | {"note": "nothing new: this is the version we have"}
        (new / "manifest.json").write_text(json.dumps(m, indent=1))
        os.replace(new, where / f"v{n}")
    (where / "dataset.json").write_text(json.dumps({"game": game, "skill": skill, "question": question, "rights": rights, "latest": n}, indent=1))  # fmt: skip
    return m


def verify(store, game, skill, version=None) -> dict:
    where = home(store, game, skill)
    have = versions(where)
    if not have or (version and version not in have):
        raise SystemExit(f"not there: {where} version {version or 'any'}")
    v = where / f"v{version or have[-1]}"
    m = json.loads((v / "manifest.json").read_text())
    for f, x in m["files"].items():
        if not re.fullmatch(r"(train|test)/\d{3}\.tar", f) or not (v / f).is_file() or sha256(v / f) != x["sha256"]:  # fmt: skip
            raise SystemExit(f"damaged or missing: {v / f}")
    return m | {"at": str(v)}


def samples(v: Path, m: dict, part: str):
    """(name, row, jpg) one after the other. Read from the tar itself: no file name in it is ever used as a path."""
    for f in sorted(x for x in m["files"] if x.startswith(part + "/")):
        with tarfile.open(v / f) as t:
            jpg = None
            for e in t:
                data = t.extractfile(e).read()
                if e.name.endswith(".jpg"):
                    jpg = data
                else:
                    yield Path(e.name).stem, json.loads(data), jpg


def unpack(store, game, skill, part, out, version=None) -> dict:
    m, out, n = verify(store, game, skill, version), Path(out), 0
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    logs: dict = {}
    for name, r, jpg in samples(Path(m["at"]), m, part):
        run = re.sub(r"[^\w.-]", "_", r["run"]).strip(".") or "run"
        d = out / run / "tries"
        if run not in logs:
            d.mkdir(parents=True)
            logs[run] = []
        (d / f"{name}.jpg").write_bytes(jpg)
        r["place"] = f"{r['area']}:{r['place'].rsplit(':', 1)[-1]}"  # the trainers read the area from here
        logs[run].append(json.dumps(r | {"file": f"{name}.jpg"}))
        n += 1
    for run, lines in logs.items():
        (out / run / "tries" / "tries.jsonl").write_text("\n".join(lines) + "\n")
    return {"pictures": n, "runs": len(logs), "out": str(out)}


def sheet(store, game, skill, out, n: int = 100) -> dict:
    m = verify(store, game, skill)
    every = [j for _, _, j in samples(Path(m["at"]), m, "train")]
    some = [every[i] for i in np.linspace(0, len(every) - 1, min(n, len(every))).astype(int)]  # fmt: skip
    tiles = [cv2.resize(cv2.imdecode(np.frombuffer(j, np.uint8), 1), (300, 171)) for j in some]  # fmt: skip
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 8)
    cv2.imwrite(str(out), np.vstack([np.hstack(tiles[i : i + 8]) for i in range(0, len(tiles), 8)]))  # fmt: skip
    return {"sheet": str(out), "pictures": len(some)}


def _api():
    from huggingface_hub import HfApi

    return HfApi()


def _used(api, repo: str) -> int:
    """Bytes in everything private of this account."""
    n, who = 0, repo.split("/")[0]
    for kind, every in (("dataset", api.list_datasets), ("model", api.list_models), ("space", api.list_spaces)):  # fmt: skip
        for r in every(author=who):
            if r.private:
                n += sum(s.size or 0 for s in api.repo_info(r.id, repo_type=kind, files_metadata=True).siblings)  # fmt: skip
    return n


def put(store, game, skill, repo=REPO, looked_at=0, api=None) -> dict:
    api, m = api or _api(), verify(store, game, skill)
    if m["rights"] != "free" and looked_at < 100:
        raise SystemExit("a person looks at the sheet first (100 pictures: no number, chat or names to read), then --looked-at 100")  # fmt: skip
    api.create_repo(repo, repo_type="dataset", private=True, exist_ok=True)
    if api.repo_info(repo, repo_type="dataset").private is not True:
        raise SystemExit(f"{repo} is not private: nothing was uploaded")
    size, used = sum(x["bytes"] for x in m["files"].values()), _used(api, repo)
    if used + size > ROOM["pro" if api.whoami().get("isPro") else "free"]:
        raise SystemExit(f"too much for the room that costs nothing: {used / 1e9:.1f} GB there, {size / 1e9:.1f} GB more")  # fmt: skip
    to = f"{game}/{skill}/v{m['version']}"
    if api.file_exists(repo, f"{to}/manifest.json", repo_type="dataset"):
        there = json.loads(Path(api.hf_hub_download(repo, f"{to}/manifest.json", repo_type="dataset")).read_text())  # fmt: skip
        if there["files"] != m["files"]:
            raise SystemExit(f"{to} is there with other pictures: a version is never changed")  # fmt: skip
        return {"repo": repo, "version": m["version"], "note": "was already there"}
    api.upload_folder(repo_id=repo, repo_type="dataset", folder_path=str(home(store, game, skill)), path_in_repo=f"{game}/{skill}",
                      allow_patterns=["dataset.json", f"v{m['version']}/**"], commit_message=f"{game} {skill} v{m['version']}")  # fmt: skip
    return {"repo": repo, "private": True, "version": m["version"], "mb": round(size / 1e6, 1), "mb_there_before": round(used / 1e6, 1)}  # fmt: skip


def get(store, game, skill, version=None, repo=REPO, api=None) -> dict:
    api, where = api or _api(), home(store, game, skill)
    if version is None:
        version = json.loads(Path(api.hf_hub_download(repo, f"{game}/{skill}/dataset.json", repo_type="dataset")).read_text())["latest"]  # fmt: skip
    if version not in versions(where):
        api.snapshot_download(repo, repo_type="dataset", local_dir=str(store), allow_patterns=[f"{game}/{skill}/dataset.json", f"{game}/{skill}/v{version}/**"])  # fmt: skip
    return verify(store, game, skill, version)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("build", "verify", "sheet", "put", "get", "unpack"))
    ap.add_argument("--store", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--version", type=int)
    ap.add_argument("--runs")
    ap.add_argument("--areas", help="json file: run -> area number")
    ap.add_argument("--test", default="", help="areas for the test, with commas")
    ap.add_argument("--rights", choices=("free", "private"), default="private")
    ap.add_argument("--question", default="")
    ap.add_argument("--part", choices=("train", "test"), default="train")
    ap.add_argument("--out")
    ap.add_argument("--looked-at", type=int, default=0)
    a = ap.parse_args(argv)
    one = (a.store, a.game, a.skill)
    if a.what == "build":
        areas = json.loads(Path(a.areas).read_text()) if a.areas else None
        r = build(a.runs, *one, [t for t in a.test.split(",") if t], a.rights, areas, question=a.question)  # fmt: skip
    elif a.what == "verify":
        r = verify(*one, a.version)
    elif a.what == "sheet":
        r = sheet(*one, a.out)
    elif a.what == "put":
        r = put(*one, looked_at=a.looked_at)
    elif a.what == "get":
        r = get(*one, a.version)
    else:
        r = unpack(*one, a.part, a.out, a.version)
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    sys.exit(main())
