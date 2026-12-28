"""The training from the PC's own walks: areas stay apart, the test is decided once and played once."""

import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("torch")
pytest.importorskip("torchvision")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "outdoor_obstacles"))
import genshin_train as gt  # noqa: E402


def walks(root, areas=5, each=12, places=True):
    r = np.random.default_rng(0)
    for a in range(areas):
        d = root / f"run{a}" / "tries"
        d.mkdir(parents=True)
        with (d / "tries.jsonl").open("w") as f:
            for i in range(each):
                shut = i % 3 == 0
                im = np.full((256, 448, 3), 40 if shut else 200, np.uint8)
                im = cv2.add(im, r.integers(0, 20, im.shape, np.uint8))
                cv2.imwrite(str(d / f"{i}.jpg"), im)
                name = f"m-area{a}" if places else "m"
                f.write(json.dumps({"file": f"{i}.jpg", "label": "blocked" if shut else "open", "rel": 0, "place": f"{name}:1,2"}) + "\n")  # fmt: skip


def test_areas_are_kept_apart_also_when_the_recorder_did_not_know_them(tmp_path):
    walks(tmp_path / "a")
    assert len({r["area"] for r in gt.runs(tmp_path / "a")}) == 5
    walks(tmp_path / "b", places=False)
    rows = gt.runs(tmp_path / "b", {"run0": 1, "run1": 1, "run2": 2})
    assert {r["run"]: r["area"] for r in rows} == {"run0": "area1", "run1": "area1", "run2": "area2", "run3": "m", "run4": "m"}  # fmt: skip


def test_not_enough_is_not_ready(tmp_path):
    walks(tmp_path)
    p = gt.plan(gt.runs(tmp_path))
    assert not p["ready"] and not p["enough"]["pictures"]


def test_folds_never_split_an_area():
    rows = [{"area": f"a{i % 7}", "run": f"r{i % 14}"} for i in range(200)]
    f = gt.folds(rows)
    assert set(f) == {0, 1, 2}
    assert all(len({k for r, k in zip(rows, f) if r["area"] == a}) == 1 for a in {r["area"] for r in rows})  # fmt: skip


def test_the_whole_way_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gt, "NEED", {"pictures": 50, "not_open": 10, "areas": 3})
    monkeypatch.setattr(gt, "TEST_NOT_OPEN", 4)
    monkeypatch.setattr(gt, "TEST_SHARE", 0.5)
    monkeypatch.setattr(gt, "WIDE", 128)
    real = gt.we.WayEyes
    monkeypatch.setattr(gt.we, "WayEyes", lambda pretrained=False, drop=0.4, wide=128: real(False, 0.0, wide))  # fmt: skip
    walks(tmp_path / "runs", each=15)
    home = ["--home", str(tmp_path / "home")]
    assert gt.main(["plan", "--runs", str(tmp_path / "runs"), *home]) == 0
    test = json.loads((tmp_path / "home" / "split.json").read_text())["test"]
    assert len(test) == 2
    with pytest.raises(SystemExit, match="look at the sheet"):
        gt.main(["train", *home])
    assert gt.main(["sheet", *home]) == 0
    assert gt.main(["train", "--labels-right", "100", "--epochs", "1", *home]) == 0
    monkeypatch.setattr(gt, "GO", 1.1)
    with pytest.raises(SystemExit, match="record more"):
        gt.main(["test", *home])
    assert not (tmp_path / "home" / "genshin_test.json").exists()
    monkeypatch.setattr(gt, "GO", 0.0)
    assert gt.main(["test", *home]) == 0
    r = json.loads((tmp_path / "home" / "genshin_test.json").read_text())
    assert set(r["areas"]) == set(test)
    assert (tmp_path / "home" / "passed.json").exists() == r["pass"]
    for again in ("test", "train"):
        with pytest.raises(SystemExit, match="was played"):
            gt.main([again, "--labels-right", "100", *home])
