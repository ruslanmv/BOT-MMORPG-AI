"""Eyes asked for metres instead of open or closed: the answers and the measure."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("torch")
pytest.importorskip("torchvision")
pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_obstacles")
)
import physics_eyes as pe  # noqa: E402


def test_metres_are_asked_as_four_questions_and_closed_as_the_last_of_them():
    rows = [
        {"label": "wall", "metres": 0.5},
        {"label": "edge", "metres": 2.5},
        {"label": "open", "metres": 6},
    ]
    m, c = pe.answers(rows, "metres"), pe.answers(rows, "closed")
    assert m.tolist() == [[1, 1, 1, 1], [0, 0, 1, 1], [0, 0, 0, 0]]
    assert c[:, 0].tolist() == m[:, -1].tolist()


def test_auc_counts_ties_half():
    s = np.array([1, 1, 0, 0])
    assert pe.auc(np.array([2.0, 3, 0, 1]), s) == 1
    assert pe.auc(np.array([1.0, 1, 1, 1]), s) == 0.5
