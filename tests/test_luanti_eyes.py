"""The Luanti wood player's eyes load through the app's safety check and see the same as the tested network."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")
pytest.importorskip("numpy")

from bot_mmorpg.plugins.ai_training import export as ex  # noqa: E402
from bot_mmorpg.plugins.ai_training import store  # noqa: E402

EYES = Path(__file__).resolve().parents[1] / "devtools" / "luanti_wood" / "eyes.py"


def bundle(d: Path):
    spec = importlib.util.spec_from_file_location("luanti_wood_eyes_dev", EYES)
    dev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dev)
    torch.manual_seed(1)
    net = dev.Eyes().eval()
    d.mkdir(parents=True, exist_ok=True)
    torch.save({"model_state_dict": net.state_dict()}, d / "model.pth")
    man = {
        "bundle_version": 1,
        "architecture": "luanti_wood_eyes",
        "weights_file": "model.pth",
        "weights_sha256": hashlib.sha256((d / "model.pth").read_bytes()).hexdigest(),
        "preprocessing": {"input_shape": [144, 256, 3]},
    }
    (d / "student_manifest.json").write_text(json.dumps(man))
    return net


def test_loads_safely_and_sees_the_same(tmp_path):
    net = bundle(tmp_path / "b")
    app, _ = ex.load_bundle(tmp_path / "b")
    x = torch.randint(0, 255, (1, 3, 144, 256), dtype=torch.uint8)
    with torch.no_grad():
        for a, b in zip(net(x), app(x)):
            assert torch.equal(a, b)


def test_changed_weights_are_refused(tmp_path):
    bundle(tmp_path / "b")
    with (tmp_path / "b" / "model.pth").open("ab") as f:
        f.write(b"x")
    with pytest.raises(ex.ExportError):
        ex.load_bundle(tmp_path / "b")


def test_try_on_one_picture_explains_why_not(tmp_path):
    from io import BytesIO

    image = pytest.importorskip("PIL.Image")
    repo = "ruslanmv/autoteach-luanti-wood"
    bundle(store._store_dir(tmp_path) / repo.replace("/", "__"))
    png = BytesIO()
    image.new("RGB", (320, 180)).save(png, "PNG")
    with pytest.raises(store.StoreError, match="plays the game itself"):
        store.try_image(repo, tmp_path, png.getvalue())
