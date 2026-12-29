"""The school for the way eyes (devtools/open_datasets/school.py): answers, players kept apart, and its body fits the way eyes."""

import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")
pytest.importorskip("cv2")
DEV = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(DEV / "open_datasets"), str(DEV / "outdoor_obstacles")]
import school  # noqa: E402
import way_eyes  # noqa: E402


def test_answers_and_blind_guessing():
    rows = [{"turn": t, "jump": j} for t, j in ((-40, 0), (3, 0.5), (40, 0), (-5, 0))]
    turn, jump = school.answers(rows)
    assert turn.tolist() == [0, 1, 2, 1] and jump.tolist() == [0, 1, 0, 0]
    assert school.balanced(torch.ones(4), turn, 3) == pytest.approx(1 / 3)


def test_a_player_is_always_on_the_same_side():
    names = [f"Player{i}" for i in range(200)]
    share = sum(map(school.apart, names)) / 200
    assert 0.1 < share < 0.3 and school.apart("Player7") == school.apart("Player7")


def test_the_body_is_a_start_for_the_way_eyes(tmp_path):
    a, b = way_eyes.WayEyes(), way_eyes.WayEyes()
    torch.save({"body": a.body.state_dict()}, tmp_path / "body.pt")
    b.body.load_state_dict(torch.load(tmp_path / "body.pt", weights_only=True)["body"])
    x = torch.zeros(1, 3, way_eyes.H, way_eyes.W)
    assert torch.equal(a.body.eval()(x), b.body.eval()(x))
