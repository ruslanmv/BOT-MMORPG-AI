"""Showcase worker: the QA that every presentation video must pass (30 fps, exact frames)."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "showcase"))

pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs ffmpeg"
)


def _video(path, seconds, fps=30, size="1280x720", pix="yuv420p"):
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", f"testsrc2=size={size}:rate={fps}", "-t", str(seconds),
         "-c:v", "libx264", "-pix_fmt", pix, str(path)],
        check=True,
    )  # fmt: skip
    return path


def test_qa_accepts_exact_30fps_video(tmp_path):
    import showcase as sc

    p = sc.probe(_video(tmp_path / "ok.mp4", 2))
    assert p["frames"] == 60 and p["fps"] == "30/1"
    assert sc.qa(p, 2) == []


def test_qa_rejects_wrong_fps_frames_and_size(tmp_path):
    import showcase as sc

    assert sc.qa(sc.probe(_video(tmp_path / "a.mp4", 2, fps=25)), 2)
    assert sc.qa(sc.probe(_video(tmp_path / "b.mp4", 1)), 2)  # too few frames
    assert sc.qa(sc.probe(_video(tmp_path / "c.mp4", 2, size="640x360")), 2)


def test_overlay_draws_inside_the_frame_and_keeps_size():
    from PIL import Image

    import showcase as sc

    img = Image.new("RGB", (sc.W, sc.H), (40, 120, 40))
    out = sc.overlay(
        img, "Game", "What is this?", "summer", 0.8, "Live gameplay · 30 fps"
    )
    assert out.size == (sc.W, sc.H)
    # the bottom 28 px (the game's own toolbar) are left untouched
    assert out.crop((0, sc.H - 28, sc.W, sc.H)).getcolors() == [
        (sc.W * 28, (40, 120, 40))
    ]


def test_showcase_is_separate_from_factory_and_evidence():
    src = (ROOT / "devtools" / "showcase" / "showcase.py").read_text()
    assert "evidence.mp4" not in src.replace("(``evidence.mp4``)", "")
    assert 'f"showcase/{name}.mp4"' in src
    factory = (ROOT / "devtools" / "sim_games" / "factory.py").read_text()
    assert "showcase" not in factory


def test_compress_keeps_the_original_and_records_how(tmp_path):
    import json

    import showcase as sc

    d = tmp_path / "autoteach-x"
    d.mkdir()
    _video(d / "showcase.mp4", 2)
    (d / "showcase.json").write_text(json.dumps({"qa": {"passed": True}}))
    enc = sc.compress(
        __import__("argparse").Namespace(dir=str(d), crf=30, preset="veryfast")
    )
    assert (d / "showcase-original.mp4").exists() and (d / "showcase.mp4").exists()
    assert enc["original"]["hf_path"] == "showcase/originals/autoteach-x.mp4"
    assert "crf 30" in enc["compressed"]["settings"]
    assert 0 < enc["compressed"]["ssim_vs_original"] <= 1
    assert sc.qa(sc.probe(d / "showcase.mp4"), 2) == []
    man = json.loads((d / "showcase.json").read_text())
    assert man["encodes"]["compressed"]["bytes"] == (d / "showcase.mp4").stat().st_size
