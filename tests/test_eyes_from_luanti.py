import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "learning_lab"))
import eyes_from_luanti as ef  # noqa: E402


def test_whole_areas_are_kept_unseen_and_unknown_areas_never_are():
    areas = {"r1": 10, "r2": 10, "r3": 14, "r4": 16, "r5": 18, "r6": 33, "r7": None}
    held = ef.split(areas)
    assert held == {18}  # every fourth known area, sorted: 10, 14, 16, [18], 33
    assert None not in held


def test_the_area_comes_from_the_last_line_of_the_run_log(tmp_path):
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "log.txt").write_text(
        "start\n" + json.dumps({"area": 47}) + "\n", encoding="utf-8"
    )
    assert ef.area_of(tmp_path, "run") == 47
    assert ef.area_of(tmp_path, "missing") is None


def test_a_run_that_teleported_has_no_trusted_area(tmp_path):
    (tmp_path / "run").mkdir()
    line = {
        "area": 10,
        "teleports": {"tried": 1, "worked": 1},
        "stopped": "teleported to a new area (area 10)",
    }
    (tmp_path / "run" / "log.txt").write_text(json.dumps(line) + "\n", encoding="utf-8")
    assert (
        ef.area_of(tmp_path, "run") is None
    )  # the pictures were taken in the old area


def test_calibration_and_test_areas_never_overlap():
    areas = {f"r{i}": a for i, a in enumerate([10, 14, 16, 18, 33, 34, 35, 37, 38, 40])}
    assert (
        ef.split(areas)
        and ef.calibration(areas)
        and not (ef.split(areas) & ef.calibration(areas))
    )


def test_the_deployed_eyes_average_every_network_and_its_mirror():
    import torch

    class Fixed(torch.nn.Module):
        wide = 320

        def __init__(self, ahead):
            super().__init__()
            self.ahead = ahead

        def forward(self, x):
            out = torch.full((len(x), 3), -10.0)
            out[:, 1] = self.ahead
            return out

    x = torch.zeros((2, 3, 180, 320), dtype=torch.uint8)
    p = ef.deployed([Fixed(0.0), Fixed(100.0)], x, "cpu")
    assert abs(float(p[0]) - 0.75) < 1e-4  # (0.5 + 0.5 + 1 + 1) / 4
