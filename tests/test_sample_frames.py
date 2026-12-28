"""Offline sampling only. Fake free disk values so real storage is never required."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "meeting_review")
)
import sample_frames as sf  # noqa: E402


@pytest.fixture
def folders(tmp_path, monkeypatch):
    folder = tmp_path / "videos"
    folder.mkdir()
    monkeypatch.setattr(
        sf.shutil, "disk_usage", lambda _: SimpleNamespace(free=30 * sf.GB)
    )
    return folder, tmp_path / ".dev-data" / "review-frames"


def test_full_frame_midpoints_in_rounds_and_sources_unchanged(folders):
    videos, out = folders
    for name in ("a.avi", "b.avi"):
        movie = cv2.VideoWriter(
            str(videos / name), cv2.VideoWriter_fourcc(*"MJPG"), 4, (64, 48)
        )
        if not movie.isOpened():
            pytest.skip("OpenCV has no MJPG encoder")
        for i in range(8):
            movie.write(np.full((48, 64, 3), 20 * i, np.uint8))
        movie.release()
    originals = {p: p.read_bytes() for p in videos.iterdir()}
    stats = sf.sample(videos, out, max_frames=4)
    assert stats["saved"] == 4 and stats["unavailable"] == 0
    rows = [json.loads(s) for s in (out / "manifest.jsonl").read_text().splitlines()]
    assert [(r["source"], r["nominal_s"]) for r in rows] == [
        ("a.avi", 0.5),
        ("b.avi", 0.5),
        ("a.avi", 1.5),
        ("b.avi", 1.5),
    ]
    for row in rows:
        path = out / row["file"]
        assert path.parent.name == "pictures" and path.stem.isdigit()
        image = cv2.imread(str(path))
        assert image.shape == (48, 64, 3)
        assert abs(image.mean() - row["frame"] * 20) < 3
    assert {p: p.read_bytes() for p in videos.iterdir()} == originals
    assert stats["bytes"] == sum(
        f.stat().st_size for f in out.rglob("*") if f.is_file()
    )
    with pytest.raises(FileExistsError):
        sf.sample(videos, out)


def test_refuse_non_private_or_low_reserve(folders):
    videos, out = folders
    with pytest.raises(ValueError, match="private"):
        sf.sample(videos, videos / "public")
    with pytest.raises(ValueError, match="15 GB"):
        sf.sample(videos, out, reserve_gb=14)
    with pytest.raises(ValueError, match="no local videos"):
        sf.sample(videos, out)


def test_reserve_checked_before_start_and_after_encoding(folders, monkeypatch):
    videos, out = folders
    source = videos / "run.mp4"
    source.touch()
    space = SimpleNamespace(free=14 * sf.GB)
    monkeypatch.setattr(sf.shutil, "disk_usage", lambda _: space)
    assert sf.sample(source, out)["stop"] == "disk reserve"
    assert not out.exists()
    space.free = 21 * sf.GB

    def fake(source, i, count):
        if i == 1:
            space.free = 19 * sf.GB
        return i, i, b"frame"

    monkeypatch.setattr(sf, "_sample", fake)
    stats = sf.sample(source, out, max_frames=3)
    assert stats["saved"] == 1 and stats["stop"] == "disk reserve"
    assert len(list(out.rglob("*.png"))) == 1


def test_byte_budget_and_missing_samples(folders, monkeypatch):
    videos, out = folders
    (videos / "run.mp4").touch()
    monkeypatch.setattr(
        sf, "_sample", lambda p, i, n: None if i == 0 else (i, i, bytes(500_000))
    )
    stats = sf.sample(videos, out, max_frames=3, max_mb=1)
    assert stats["unavailable"] == stats["saved"] == 1
    assert stats["bytes"] <= 1_000_000 and stats["stop"] == "byte cap"


def test_small_budget_spans_sorted_files_before_looking(folders, monkeypatch):
    videos, out = folders
    for i in range(10):
        (videos / f"{i}.mp4").touch()
    picks = []

    def fake(source, i, count):
        picks.append((source.name, i, count))
        return 0, 0, b"frame"

    monkeypatch.setattr(sf, "_sample", fake)
    assert sf.sample(videos, out, max_frames=2)["saved"] == 2
    assert picks == [("2.mp4", 0, 1), ("7.mp4", 0, 1)]
