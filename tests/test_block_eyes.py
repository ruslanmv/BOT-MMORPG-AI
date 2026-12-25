"""The app can load the Luanti wood player's eyes (docs/luanti-wood-task.md) and they equal the trained network."""

import hashlib
import importlib
import io
import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")

from bot_mmorpg.plugins.ai_training import export as ex  # noqa: E402
from bot_mmorpg.plugins.ai_training import store  # noqa: E402
from bot_mmorpg.plugins.gameplay import block_eyes as be  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _bundle(folder: Path) -> Path:
    torch.manual_seed(3)
    folder.mkdir(parents=True)
    torch.save(
        {"model_state_dict": be.build_model().state_dict()}, folder / "model.pth"
    )
    sha = hashlib.sha256((folder / "model.pth").read_bytes()).hexdigest()
    (folder / "student_manifest.json").write_text(json.dumps({
        "bundle_version": 1, "architecture": be.ARCHITECTURE, "weights_file": "model.pth", "weights_sha256": sha,
        "model_id": "t", "game_id": "luanti", "preprocessing": {"input_shape": [144, 256, 3]},
        "label_schema": {"type": "grid", "classes": be.KINDS}}), encoding="utf-8")  # fmt: skip
    return folder


def test_a_package_loads_and_gives_a_map(tmp_path):
    model, man = ex.load_bundle(_bundle(tmp_path / "b"))
    kinds, dist = model(torch.zeros(1, 3, 144, 256, dtype=torch.uint8))
    assert kinds.shape == (1, 5, 18, 32) and dist.shape == (1, 18, 32)
    assert man["architecture"] == be.ARCHITECTURE


def test_the_app_copy_equals_the_training_network():
    sys.path.insert(0, str(ROOT / "devtools" / "luanti_wood"))
    try:
        dev = importlib.import_module("eyes")
        a, b = dev.Eyes().eval(), be.build_model().eval()
        b.load_state_dict(a.state_dict())
        x = torch.randint(0, 255, (2, 3, 144, 256), dtype=torch.uint8)
        with torch.no_grad():
            assert all(torch.equal(p, q) for p, q in zip(a(x), b(x)))
        assert dev.KINDS == be.KINDS
    finally:
        sys.path.pop(0)
        sys.modules.pop("eyes", None)


def test_try_it_says_what_is_in_the_middle(tmp_path):
    from PIL import Image

    repo = "ruslanmv/autoteach-luanti-wood"
    _bundle(tmp_path / "premium" / "store" / repo.replace("/", "__"))
    buf = io.BytesIO()
    Image.new("RGB", (640, 360), (120, 160, 90)).save(buf, "PNG")
    r = store.try_image(repo, tmp_path, buf.getvalue())
    assert r["label"] in be.KINDS and abs(sum(s["p"] for s in r["scores"]) - 1) < 0.01
