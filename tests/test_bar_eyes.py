"""Near, covered and touching health bars are found, and what only looks like one is not."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "bar_eyes"))
import bars  # noqa: E402

RED = (88, 88, 250)


def grass():
    r = np.random.default_rng(0)
    im = np.full((1080, 1920, 3), (60, 140, 90), np.uint8)
    return cv2.add(im, r.integers(0, 12, im.shape, np.uint8))


def soft(im):
    return cv2.GaussianBlur(im, (3, 3), 0.6)


def x(boxes):
    return [(round(b[0] * 1920), round(b[2] * 1920)) for b in boxes]


@pytest.mark.parametrize(
    "long, high", [(30, 4), (60, 6), (86, 8), (150, 14), (250, 20)]
)
def test_every_size(long, high):
    im = grass()
    im[500 : 500 + high, 700 : 700 + long] = RED
    ((a, b),) = x(bars.find(soft(im)))
    assert abs(a - 700) <= 2 and abs(b - 700 - long) <= 2


def test_a_trunk_in_front_leaves_one_bar():
    im = grass()
    im[500:514, 700:850] = RED
    im[460:600, 760:790] = (40, 60, 80)
    ((a, b),) = x(bars.find(soft(im)))
    assert abs(a - 700) <= 2 and abs(b - 850) <= 2


def test_red_cloth_behind_it():
    im = grass()
    im[505:700, 740:900] = (30, 20, 215)
    im[500:512, 700:850] = RED
    assert len(bars.find(soft(im))) == 1


def test_what_only_looks_like_a_bar():
    im = grass()
    cv2.putText(im, "4725", (300, 400), cv2.FONT_HERSHEY_DUPLEX, 2, RED, 4, cv2.LINE_AA)
    cv2.ellipse(im, (700, 500), (22, 6), 0, 0, 360, RED, -1, cv2.LINE_AA)
    cv2.line(im, (900, 500), (1300, 520), RED, 9, cv2.LINE_AA)
    im[600:760, 500:640] = RED
    assert bars.find(soft(im)) == []


def test_own_health_bar_and_empty_pictures():
    im = grass()
    im[1000:1010, 700:900] = RED  # own health, at the lower edge
    assert bars.find(soft(im)) == []
    assert bars.find(np.zeros((1080, 1920, 3), np.uint8)) == []


def test_the_check_on_own_pictures(tmp_path, capsys):
    import json

    import check

    for kind in ("bar", "none"):
        (tmp_path / kind).mkdir()
        for i in range(2):
            im = grass()
            if kind == "bar":
                im[500:514, 700:850] = RED
            cv2.imwrite(str(tmp_path / kind / f"{i}.png"), soft(im))
    args = ["--with-bar", str(tmp_path / "bar"), "--without", str(tmp_path / "none")]
    assert check.main(args) == 1  # two pictures are not enough to pass
    r = json.loads(capsys.readouterr().out)
    assert (r["today"]["found"], r["new"]["found"], r["new"]["wrong"]) == (0, 2, 0)
