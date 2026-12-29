import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "learning_lab"))
import video_features as vf  # noqa: E402


def test_a_smooth_turn_stays_smooth_between_notes():
    # notes once a second, turning 20 degrees a second; pictures twice a second (ChatGPT's 0, 20, 0, 20 case)
    notes = [
        {"t": float(t), "camera": (350 + 20 * t) % 360, "at": [float(t), 0.0]}
        for t in range(5)
    ]
    cams = [vf.between(notes, t / 2)[0] for t in range(9)]
    steps = [round((b - a + 180) % 360 - 180, 1) for a, b in zip(cams, cams[1:])]
    assert steps == [10.0] * 8  # through north too (350 -> 10)
    assert vf.between(notes, 7.0) is None


def test_the_place_moves_between_notes_and_keys_stay_the_nearest():
    notes = [
        {"t": 0.0, "camera": 0, "at": [0, 0], "keys": "w"},
        {"t": 1.0, "camera": 0, "at": [4, 0], "keys": "a"},
    ]
    lab = vf.labels(notes, [], 0.25)
    assert lab["at"] == [1.0, 0.0] and lab["keys"] == "w"
