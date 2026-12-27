"""Use only synthetic pictures and a fake digit reader. No PC session or OCR install."""

import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map")
)
import health_audit as audit  # noqa: E402


@pytest.fixture
def saved(tmp_path, monkeypatch):
    root = tmp_path / ".dev-data"
    monkeypatch.setattr(audit, "PRIVATE", root)
    pics = root / "pictures"
    pics.mkdir(parents=True)
    cal, labels = root / "calibration.json", root / "labels.json"
    audit.Calibration(
        "fake",
        (300, 100),
        (55, 45, 37),
        200,
        confirmed=True,
        status={"health": [1 / 6, 0.8, 5 / 6, 0.9]},
    ).save(cal)
    for i, fill in enumerate((0.31, 0.35, 0, 0.95, 0.7)):
        image = np.zeros((100, 300, 3), np.uint8)
        image[80:90, 50 : 50 + round(fill * 200)] = (60, 230, 150)
        assert cv2.imwrite(str(pics / f"private{i}.png"), image)
    labels.write_text(
        json.dumps(
            {
                "private0.png": "29/100",
                "private1.png": "70/100",
                "private2.png": "0/100",
                "private3.png": None,
            }
        )
    )
    return cal, pics, labels


def test_aggregate_only_and_optional_local_ocr(saved, monkeypatch, capsys):
    cal, pics, labels = saved
    args = ["--calibration", str(cal), "--pictures", str(pics), "--labels", str(labels)]
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", None)
    assert audit.main(args) == 0
    output = capsys.readouterr().out
    assert "private" not in output and "29/100" not in output
    result = json.loads(output)
    assert result == {
        "pictures": 5,
        "labeled": 3,
        "unlabeled": 2,
        "labeled_below_stop": 2,
        "bar": {
            "read": 2,
            "abstained": 1,
            "coverage": 0.6667,
            "within_5pp": 1,
            "over_5pp": 0,
            "under_5pp": 1,
            "missed_stop": 1,
            "false_heal": 1,
            "missed_heal": 0,
        },
    }
    predictions = iter([["29 / 100", 0.98], ["70/100", 0.79], ["0/100", 0.91]])

    def fake(strip, **kwargs):
        assert strip.shape == (30, 360, 3)
        assert kwargs == dict(use_det=False, use_cls=False, use_rec=True)
        return [next(predictions)], None

    telemetry = []
    monkeypatch.setitem(
        sys.modules,
        "onnxruntime",
        types.SimpleNamespace(disable_telemetry_events=lambda: telemetry.append("off")),
    )
    monkeypatch.setitem(
        sys.modules,
        "rapidocr_onnxruntime",
        types.SimpleNamespace(RapidOCR=lambda **kw: fake),
    )
    assert audit.main(args + ["--ocr"]) == 0
    assert telemetry == ["off"]
    both = json.loads(capsys.readouterr().out)
    assert both["bar"] == result["bar"]
    assert both["ocr"]["abstained"] == 1 and both["ocr"]["missed_stop"] == 0


@pytest.mark.parametrize(
    "text", ["1/0", "11/10", "10/10 HP", "O/10", "1.5/2", "-2/10", 0]
)
def test_invalid_readings_are_unknown(text):
    assert audit.fraction(text) is None


@pytest.mark.parametrize(
    "rows", [None, [], [None], [["1/2", None]], [["1/2", 0.99], ["1/2", 0.99]]]
)
def test_ambiguous_results_abstain(rows):
    box = np.zeros((10, 200, 3), np.uint8)
    assert audit.read_digits(box, lambda *a, **k: (rows, None)) is None


def test_thresholds_are_strict():
    score = audit.summary([(0.45, 0.5), (0.50, 0.45), (0.30, 0.40)])
    assert score["over_5pp"] == 1 and score["under_5pp"] == 0
    assert (
        score["missed_stop"] == 0 and score["missed_heal"] == score["false_heal"] == 1
    )
    assert audit.summary([])["coverage"] is None


@pytest.mark.parametrize(
    "bad",
    [
        '{"../outside.png": null}',
        '{"private0.png": "2/1"}',
        '{"private0.png": null, "private0.png": "1/2"}',
    ],
)
def test_invalid_labels_are_refused(saved, bad):
    cal, pics, labels = saved
    labels.write_text(bad)
    with pytest.raises(audit.InvalidAudit):
        audit.audit(cal, pics, labels)


def test_private_inputs_and_confirmed_frame_size_are_required(saved):
    cal, pics, labels = saved
    with pytest.raises(audit.InvalidAudit):
        audit.audit(cal, pics, cal.parent / ".." / "outside.json")
    obj = audit.Calibration.load(cal)
    obj.confirmed = False
    obj.save(cal)
    with pytest.raises(audit.InvalidAudit):
        audit.audit(cal, pics, labels)
    obj.confirmed, obj.frame = True, (600, 200)
    obj.save(cal)
    with pytest.raises(audit.InvalidAudit):
        audit.audit(cal, pics, labels)


@pytest.mark.parametrize("there", [True, False])
def test_image_link_cannot_leave_private_folder(saved, tmp_path, there):
    cal, pics, labels = saved
    if there:  # a real picture outside, not only a dead link
        inside = next(p for p in pics.iterdir() if p.suffix == ".png")
        (tmp_path / "outside.png").write_bytes(inside.read_bytes())
    try:
        (pics / "outside.png").symlink_to(tmp_path / "outside.png")
    except OSError:
        pytest.skip("This system does not allow symlinks.")
    with pytest.raises(audit.InvalidAudit, match=".dev-data" if there else None):
        audit.audit(cal, pics, labels)
