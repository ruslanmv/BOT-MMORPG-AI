"""Delete run videos on the PC whose training features are proven to be in the PRIVATE dataset. Videos themselves are never uploaded
(the owner, 2026-12-29: "No videos upload", "Only dataset", "With features from videos that can be used for training"; and "delete
videos because we full the drives of video").

First: learning_lab/video_features.py (pictures and labels of every run), then upload_private.py for that dataset folder. Then:

    ... free_video_space.py --videos F:\\botmmo-recordings\\genshin-videos --dataset .dev-data\\datasets\\genshin-walk      # only looks
    ... the same with --delete                                                                                       # deletes for good

**A deleted video cannot be fetched back.** One goes only when its run's folder has labels, every labelled picture is there, and every file
of it is online with the same content. Everything else stays and is listed with its reason. Notes, pictures and models are never touched.
Every deleted video is noted in deleted-videos.jsonl beside the video folder."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

VIDEOS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".ts"}
REPO, NAME = "ruslanmv/bot-mmorpg-ai-genshin-private", "datasets_genshin_walk"


def same(p: Path, there: tuple) -> bool:
    """``there`` is (size, sha256 or None, git blob id): small files have only the last one online."""
    data = p.read_bytes()
    size, sha, blob = there
    if len(data) != size:
        return False
    if sha:
        return hashlib.sha256(data).hexdigest() == sha
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == blob


def online(repo: str) -> dict:
    """{path: (size, sha256, blob id)} of the dataset; refuses one that is not private."""
    from huggingface_hub import HfApi

    info = HfApi().dataset_info(repo, files_metadata=True)
    if not info.private:
        raise SystemExit(f"{repo} is not private: nothing deleted")
    return {
        s.rfilename: (s.size, s.lfs.sha256 if s.lfs else None, s.blob_id)
        for s in info.siblings
    }


def missing(run: Path, name: str, there: dict) -> str | None:
    """Why the features of this run do not replace its video yet; None when they do."""
    if not (run / "labels.jsonl").is_file():
        return "no features made"
    rows = (run / "labels.jsonl").read_text(encoding="utf-8").splitlines()
    frames = [json.loads(x)["frame"] for x in rows if x.strip()]
    if not frames:
        return "no pictures with labels"
    for f in ["labels.jsonl", *frames]:
        path = f"{name}/{run.name}/{f}"
        if not (run / f).is_file():
            return "a labelled picture is missing here"
        if path not in there:
            return "features not online"
        if not same(run / f, there[path]):
            return "features differ online"
    return None


def clear(
    videos: Path, dataset: Path, name: str, there: dict, delete: bool, now=None
) -> dict:
    now = now or time.time()
    videos = videos.resolve(strict=True)
    out = {"ready": 0, "ready_gb": 0.0, "deleted": 0, "kept": {}, "kept_gb": 0.0}
    for p in sorted(videos.rglob("*")):
        if p.suffix.lower() not in VIDEOS or not (p.is_file() or p.is_symlink()):
            continue
        if p.is_symlink() or not p.resolve().is_relative_to(videos):
            why, size = "a link", 0
        else:
            size = p.stat().st_size
            if now - p.stat().st_mtime < 3600:
                why = "changed in the last hour"
            else:
                why = missing(dataset / p.stem, name, there)
        if why:
            out["kept"].setdefault(why, []).append(p.name)
            out["kept_gb"] += size / 1e9
            continue
        out["ready"] += 1
        out["ready_gb"] += size / 1e9
        if delete:
            with (videos.parent / "deleted-videos.jsonl").open(
                "a", encoding="utf-8"
            ) as f:
                f.write(json.dumps({"video": p.name, "size": size, "features": f"{name}/{p.stem}", "time": int(now)}) + "\n")  # fmt: skip
            p.unlink()
            out["deleted"] += 1
    return out | {k: round(out[k], 2) for k in ("ready_gb", "kept_gb")}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--videos", type=Path, required=True)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--name", default=NAME, help="its folder in the dataset online")
    ap.add_argument("--delete", action="store_true")
    a = ap.parse_args(argv)
    r = clear(a.videos, a.dataset, a.name, online(a.repo), a.delete)
    r["kept"] = {k: [len(v), v[:3]] for k, v in r["kept"].items()}
    print(json.dumps(r))


if __name__ == "__main__":
    main()
