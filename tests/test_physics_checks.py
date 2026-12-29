import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "learning_lab"))
import physics_checks as pc  # noqa: E402


def _run(tmp_path, steps, incidents):
    r = tmp_path / "explore-1"
    r.mkdir()
    (r / "steps.jsonl").write_text(
        "".join(json.dumps(s) + "\n" for s in steps), encoding="utf-8"
    )
    (r / "not_walking.jsonl").write_text(
        "".join(json.dumps(i) + "\n" for i in incidents), encoding="utf-8"
    )
    return r


def test_constant_speed_predicts_better_than_staying_put_and_repeats_are_counted(
    tmp_path,
):
    steps = [
        {"t": float(t), "at": [2.0 * t, 0.0], "keys": "w", "way": 90} for t in range(10)
    ]
    r = _run(tmp_path, steps, [{"t": 3.0}, {"t": 3.5}, {"t": 8.0}])
    c = pc.run_checks(r)
    assert (
        max(c["speed"]) < 1e-9 < min(c["stay"])
    )  # walking straight at 2 px/s: speed x time is exact
    assert (
        c["repeats"] == 1
    )  # 3.0 and 3.5: same place, same way; 8.0 is 10 px further on


def test_pressing_without_moving_raises_the_still_signal(tmp_path):
    steps = [
        {"t": float(t), "at": [5.0, 5.0], "keys": "w", "way": 0} for t in range(6)
    ]  # at least 5 notes make a run
    c = pc.run_checks(_run(tmp_path, steps, []))
    assert c["flags"]
