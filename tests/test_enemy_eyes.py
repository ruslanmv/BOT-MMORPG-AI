"""The monster detector: health bars by colour, labels to squares and back, honest counting, and that it can learn at all."""

import json
import sys
from argparse import Namespace
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
torch = pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "enemy_eyes"))
import healthbar  # noqa: E402

import importlib.util  # noqa: E402

_s = importlib.util.spec_from_file_location(
    "enemy_eyes_eyes", Path(healthbar.__file__).with_name("eyes.py")
)
eyes = importlib.util.module_from_spec(_s)
_s.loader.exec_module(eyes)


def _grass(seed=0, w=1280, h=720):
    r = np.random.default_rng(seed)
    small = np.clip(
        np.array([60, 140, 90]) + r.integers(-30, 30, (h // 16, w // 16, 3)), 0, 255
    ).astype(np.uint8)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)


def test_a_red_bar_is_found_and_red_flowers_and_the_own_hud_are_not():
    im = _grass()
    assert healthbar.find(im) == []
    cv2.circle(im, (300, 400), 9, (40, 40, 230), -1)  # a flower
    cv2.rectangle(
        im, (500, 690), (700, 695), (60, 60, 240), -1
    )  # where the own health is
    cv2.rectangle(im, (600, 300), (900, 520), (40, 40, 220), -1)  # a big red roof
    assert healthbar.find(im) == []
    cv2.rectangle(im, (400, 200), (459, 204), (70, 70, 250), -1)
    ((x0, y0, x1, y1),) = healthbar.find(im)
    assert (
        abs(x0 * 1280 - 400) < 2
        and abs(x1 * 1280 - 460) < 2
        and abs(y0 * 720 - 200) < 2
    )


def test_labels_become_squares_and_come_back():
    row = {
        "boxes": [[0.4, 0.3, 0.5, 0.6], [0.7, 0.5, 0.8, 0.7]],
        "unsure": [[0.1, 0.1, 0.2, 0.3]],
    }
    k, o = eyes.target(row)
    assert (k == 1).any() and (k == -1).any()
    p = torch.zeros(6, eyes.PR, eyes.PC)
    p[0], p[1] = 6.0, torch.where(torch.from_numpy(k) == 1, 12.0, -6.0)
    p[3:] = torch.from_numpy(o)
    got = sorted(eyes.decode(p))
    assert len(got) == 2
    assert np.allclose(got[0][:3], (0.45, 0.45, 0.3), atol=0.01) and np.allclose(
        got[1][:3], (0.75, 0.6, 0.2), atol=0.01
    )


def test_false_alarms_are_counted_once_per_series_and_unsure_is_not_judged():
    def row(t, boxes=(), unsure=()):
        return {
            "place": "p",
            "series": "a",
            "t": t,
            "boxes": list(boxes),
            "unsure": list(unsure),
        }

    box, ghost = [0.4, 0.4, 0.5, 0.6], (0.9, 0.9, 0.1, 0.8)
    rows = [
        row(0, [box]),
        row(1),
        row(2),
        row(3),
        row(4, [box]),
        row(5, unsure=[[0.85, 0.85, 0.95, 0.95]]),
    ]
    answers = [[(0.45, 0.5, 0.2, 0.9)], [ghost], [ghost], [], [], [ghost]]
    s = eyes.judge(rows, answers)
    assert (s["monsters"], s["found"], s["false_alarms"], s["false_pictures"]) == (
        2,
        1,
        1,
        2,
    )


def test_whole_places_are_kept_apart():
    rows = [{"place": f"p{i % 8}", "n": i} for i in range(80)]
    fit, kept = eyes.split(rows)
    assert (
        not {r["place"] for r in fit} & {r["place"] for r in kept} and len(kept) == 20
    )
    with pytest.raises(SystemExit):
        eyes.split([{"place": "one"}])


def test_it_learns_a_simple_monster_and_a_small_check_never_counts_as_passed(tmp_path):
    r = np.random.default_rng(3)
    (tmp_path / "img").mkdir()
    with (tmp_path / "labels.jsonl").open("w") as f:
        for n in range(40):
            im, boxes = _grass(n, 448, 256), []
            if n % 2:
                x, y, h = (
                    int(r.integers(60, 380)),
                    int(r.integers(70, 190)),
                    int(r.integers(25, 50)),
                )
                cv2.ellipse(im, (x, y), (h // 2, h), 0, 0, 360, (170, 40, 120), -1)
                boxes = [
                    [(x - h / 2) / 448, (y - h) / 256, (x + h / 2) / 448, (y + h) / 256]
                ]
            cv2.imwrite(str(tmp_path / "img" / f"{n}.png"), im)
            f.write(
                json.dumps(
                    {
                        "img": f"{n}.png",
                        "place": f"p{n % 5}",
                        "series": "a",
                        "t": n,
                        "boxes": boxes,
                    }
                )
                + "\n"
            )
    torch.set_num_threads(2)
    a = Namespace(
        data=str(tmp_path),
        out=str(tmp_path / "out"),
        start=None,
        no_pretrained=True,
        device="cpu",
        epochs=24,
        batch=8,
        lr=4e-3,
        every=6,
        seed=1,
    )
    s = eyes.train(a)
    assert s["found_share"] >= 0.75 and s["false_pictures"] <= 2
    assert s["pass"] is False and s["enough_to_judge"] is False
    assert (tmp_path / "out" / "eyes.pt").exists()


def test_the_bars_of_the_first_night():
    """Sizes measured live on 2026-12-28 at 1280x720: the long bar of a big enemy close by was missed."""

    def frame(*boxes):
        im = np.full((720, 1280, 3), (60, 110, 70), np.uint8)
        for x, y, w, h in boxes:
            im[y : y + h, x : x + w] = (70, 70, 250)
        return im

    bars = [(584, 209, 131, 8), (463, 291, 48, 5), (727, 439, 66, 6), (816, 453, 39, 6)]
    assert len(healthbar.find(frame(*bars))) == 4
    # two that reach under the team list on the right
    assert len(healthbar.find(frame((969, 416, 100, 8), (940, 111, 191, 11)))) == 2
    # what begins there is the game's own
    assert not healthbar.find(frame((1050, 416, 60, 5), (500, 30, 90, 6), (520, 660, 90, 5)))  # fmt: skip
    # fire and markers on the ground, a red cloth, a red roof
    assert not healthbar.find(frame((528, 402, 12, 10), (363, 503, 9, 6), (300, 300, 70, 10), (100, 200, 260, 9), (700, 500, 90, 20)))  # fmt: skip


def test_the_report_says_precision_light_and_how_long_before_the_bar():
    box, on, off = [0.4, 0.4, 0.5, 0.6], (0.45, 0.5, 0.2, 0.9), (0.9, 0.9, 0.1, 0.8)

    def row(series, t, bar=False, light="day", unsure=()):
        return {"place": "p", "series": series, "t": t, "boxes": [box], "bar": bar, "light": light, "unsure": list(unsure)}  # fmt: skip

    rows = [row("early", 0), row("early", 1), row("early", 3.5, True)]
    rows += [row("late", 0, light="rain"), row("late", 2, True, "rain")]
    rows += [row("bar at once", 0, True), row("never a bar", 0, unsure=[[0.85, 0.85, 0.95, 0.95]])]  # fmt: skip
    answers = [[], [on], [on, off], [], [on], [on], [off]]
    r = eyes.report(rows, answers)
    assert (
        r["precision"] == 0.8
    )  # 4 on a monster, 1 beside; the unsure one is not judged
    assert r["before_the_bar_s"] == {"series": 2, "found_before": 1, "median": 1.25}
    assert r["by_light"]["rain"]["found_share"] == 0.5 and r["by_light"]["day"]["monsters"] == 5  # fmt: skip
    r = eyes.report([{"place": "p", "boxes": []}], [[]])
    assert r["precision"] is None and r["before_the_bar_s"]["median"] is None
    assert list(r["by_light"]) == ["not said"]


@pytest.mark.parametrize("found, ok", [(50, True), (39, False)])
def test_the_report_does_not_change_the_rule(monkeypatch, found, ok):
    box = [0.4, 0.4, 0.5, 0.6]
    rows = [{"place": f"p{n % 3}", "series": "a", "t": (n // 3) * 5, "boxes": [box] if n < 50 else []} for n in range(200)]  # fmt: skip
    turn = iter(range(200))
    monkeypatch.setattr(eyes, "picture", lambda r: np.zeros((2, 2, 3), np.uint8))
    monkeypatch.setattr(eyes, "look", lambda *a: [(0.45, 0.5)] if next(turn) < found else [])  # fmt: skip
    s = eyes.check(None, rows)
    assert s["enough_to_judge"] and s["pass"] is ok and s["report"]["precision"] == 1.0
