"""A video is deleted only when its training features are proven to be online (devtools/windows_pc/free_video_space.py)."""

import hashlib
import json
import os
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "windows_pc"))
import free_video_space as fv  # noqa: E402


def video(d: Path, run: str, old: bool = True) -> Path:
    p = d / "videos" / f"{run}.mp4"
    p.parent.mkdir(exist_ok=True)
    p.write_bytes(b"film")
    if old:
        os.utime(p, (1_000_000, 1_000_000))
    return p


def features(d: Path, run: str, there: dict) -> Path:
    r = d / "set" / run
    (r / "frames").mkdir(parents=True)
    (r / "frames" / "1.jpg").write_bytes(run.encode())
    (r / "labels.jsonl").write_bytes(b'{"frame": "frames/1.jpg"}\n')
    for f in ("frames/1.jpg", "labels.jsonl"):
        b = (r / f).read_bytes()
        sha = hashlib.sha256(b).hexdigest() if f.endswith("jpg") else None
        blob = hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
        there[f"n/{run}/{f}"] = (len(b), sha, blob)
    return r


def test_only_videos_with_proven_features_go(tmp_path):
    there = {}
    for run in ("good", "bare", "half", "changed", "gone", "fresh"):
        video(tmp_path, run, old=run != "fresh")
        if run != "bare":
            features(tmp_path, run, there)
    del there["n/half/frames/1.jpg"]
    (tmp_path / "set" / "changed" / "frames" / "1.jpg").write_bytes(b"CHANGED")
    (tmp_path / "set" / "gone" / "frames" / "1.jpg").unlink()
    (tmp_path / "videos" / "good.jsonl").write_text("{}")
    go = (tmp_path / "videos", tmp_path / "set", "n", there)
    r = fv.clear(*go, delete=False)
    assert (r["ready"], r["deleted"]) == (1, 0)
    assert (tmp_path / "videos" / "good.mp4").exists()
    r = fv.clear(*go, delete=True)
    assert r["deleted"] == 1 and r["kept"] == {
        "no features made": ["bare.mp4"],
        "features differ online": ["changed.mp4"],
        "changed in the last hour": ["fresh.mp4"],
        "a labelled picture is missing here": ["gone.mp4"],
        "features not online": ["half.mp4"],
    }
    assert not (tmp_path / "videos" / "good.mp4").exists()
    assert (tmp_path / "videos" / "good.jsonl").exists()
    row = json.loads((tmp_path / "deleted-videos.jsonl").read_text())
    assert (row["video"], row["features"]) == ("good.mp4", "n/good")


def test_changed_labels_are_seen_too(tmp_path):
    there = {}
    video(tmp_path, "a")
    r = features(tmp_path, "a", there)
    (r / "labels.jsonl").write_bytes(b'{"frame":"frames/1.jpg" }\n')
    out = fv.clear(tmp_path / "videos", tmp_path / "set", "n", there, delete=True)
    assert out["kept"] == {"features differ online": ["a.mp4"]}


@pytest.mark.skipif(os.name == "nt", reason="links need rights on Windows")
def test_a_link_is_left_alone(tmp_path):
    there = {}
    p = video(tmp_path, "a")
    features(tmp_path, "a", there)
    p.rename(tmp_path / "elsewhere.mp4")
    p.symlink_to(tmp_path / "elsewhere.mp4")
    out = fv.clear(tmp_path / "videos", tmp_path / "set", "n", there, delete=True)
    assert out["kept"] == {"a link": ["a.mp4"]}
    assert (tmp_path / "elsewhere.mp4").exists()


def test_a_public_dataset_is_refused(monkeypatch):
    class Api:
        def dataset_info(self, repo, files_metadata):
            return types.SimpleNamespace(private=False, siblings=[])

    monkeypatch.setitem(
        sys.modules, "huggingface_hub", types.SimpleNamespace(HfApi=Api)
    )
    with pytest.raises(SystemExit, match="not private"):
        fv.online("x/y")
