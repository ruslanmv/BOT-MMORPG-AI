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
