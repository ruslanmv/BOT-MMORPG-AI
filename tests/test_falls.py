"""The fall finder: what counts as a fall, how finds are counted (no game)."""

import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "falls"))
import falls as f  # noqa: E402

T = np.arange(40) * 0.1


def path(*parts):
    """Heights from (pictures, metres a second) pieces."""
    v = np.concatenate([np.full(n, s, float) for n, s in parts])
    return 50 + np.cumsum(np.r_[0, v[:39]] * 0.1)


def test_a_real_fall_counts_and_stairs_do_not():
    fall = 50 - np.where(
        T > 1, 4.9 * (np.minimum(T, 2.3) - 1) ** 2, 0
    )  # 8 metres, free
    y = f.truth(T, fall)
    assert len(f.spans(y == 1)) == 1
    a, b = f.spans(y == 1)[0]
    assert 11 <= a <= 13 and 22 <= b <= 24
    assert (f.truth(T, path((40, -4.2))) != 1).all()  # a long slope, 16 metres down
    stairs = 50 - np.repeat(np.arange(10), 4)
    assert (f.truth(T, stairs) != 1).all()
    assert (f.truth(T, path((10, 0), (3, 6), (4, -6), (23, 0))) == 0).all()  # a jump


def test_a_small_drop_counts_as_neither():
    y = f.truth(T, 50 - np.where(T > 1, 4.9 * (np.minimum(T, 1.9) - 1) ** 2, 0))
    assert set(y) == {0, -1}


def test_finds_are_counted_once_and_single_pictures_are_nothing():
    p = np.zeros(40)
    p[[5, 12, 13, 14, 17, 18, 30, 31]] = 0.9
    assert f.finds(p, 0.5) == [(12, 18), (30, 31)]
    y = np.zeros(40, int)
    y[12:19] = 1
    r = f.score([(None, y, T, 0)], [p], 0.5)
    assert (r["falls"], r["found"], r["false"]) == (1, 1.0, 1)


def test_ground_that_rushes_up_is_up():
    land = np.random.default_rng(1).integers(0, 255, (200, 160), np.uint8)
    land = np.repeat(np.repeat(land[::4, ::4], 4, 0), 4, 1)
    pics = [
        land[2 * i : 2 * i + 90] for i in range(4)
    ]  # the picture's content moves up by 2
    move = f.movement(pics, np.arange(4) * 0.1)
    assert np.median(move[2, : f.TILES]) == pytest.approx(2 / 90 / 0.1, abs=0.08)
    assert abs(np.median(move[2, f.TILES : -1])) < 0.05


def test_the_night_s_videos_from_find_to_count(tmp_path, monkeypatch, capsys):
    import json
    import shutil

    if not shutil.which("ffmpeg"):
        pytest.skip("no ffmpeg")
    import cv2
    import videos as v

    clips, out = tmp_path / "clips", tmp_path / ".dev-data" / "night"
    clips.mkdir()
    w = cv2.VideoWriter(str(clips / "a.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30, (640, 360))  # fmt: skip
    for i in range(180):
        w.write(np.full((360, 640, 3), i, np.uint8))
    w.release()
    (clips / "broken.mp4").write_bytes(b"no video")
    assert len(v.small(clips / "a.mp4")) == pytest.approx(180, abs=3)
    monkeypatch.setattr(v.f, "load", lambda _: (None, {"limit": 0.5, "long": 2}))
    monkeypatch.setattr(v.f, "say", lambda m, move: np.isin(np.arange(len(move)), [30, 31, 32, 33]) * 0.9)  # fmt: skip
    go = ["find", "--weights", "x", "--videos", str(clips), "--out", str(out)]
    v.main(go)
    v.main(go)  # the second time nothing is read again
    assert [r["from"] for r in v.rows(out)] == [3.0]
    pic = cv2.imread(str(out / "strips" / "0001.jpg"))
    assert pic.shape == (180, 1920, 3)
    assert np.diff([pic[90, 160 + 320 * k].mean() for k in range(6)]).min() > 3  # in time order  # fmt: skip
    v.main(["sheet", "--out", str(out)])
    assert (out / "page_01.jpg").exists()
    capsys.readouterr()
    v.main(["mark", "--out", str(out), "edge", "1"])
    r = json.loads(capsys.readouterr().out)
    assert (r["videos"], r["unreadable"], r["finds"], r["were"]) == (2, 1, 1, {"edge": 1})  # fmt: skip
    with pytest.raises(SystemExit):
        v.main(["mark", "--out", str(out), "edge", "9"])
    with pytest.raises(SystemExit):
        v.main(["count", "--out", str(tmp_path / "public")])


def test_lessons_before_a_real_edge_and_none_from_other_falls():
    from devtools.falls import lessons as q

    finds = [{"n": 1, "from": 20.0, "to": 21.5}, {"n": 2, "from": 22.2, "to": 23.4}, {"n": 3, "from": 60.0, "to": 61.0}]  # fmt: skip
    got = q.moments(finds, {"1": "edge", "2": "edge", "3": "rock"}, 100.0)
    edge = [(t, n) for t, what, n, _ in got if what == "edge"]
    assert [t for t, n in edge if n == 1] == [17.5, 18.0, 18.5, 18.9, 19.3, 19.6]
    # she was still falling from the first edge
    assert not [t for t, n in edge if n == 2]
    free = [t for t, what, _, _ in got if what == "free"]
    assert free and not any(16 <= t <= 33.4 or 56 <= t <= 71 for t in free)
    assert min(np.diff(free)) >= q.APART
    assert not [m for m in q.moments([], {}, 100.0, lambda t: False)]


def test_a_fall_is_warned_only_when_it_was_early_enough():
    from devtools.falls import lessons as q

    rows = [{"what": "edge", "fall": 1, "before_s": b} for b in (2.0, 0.4)] + [{"what": "edge", "fall": 2, "before_s": b} for b in (2.0, 0.4)]  # fmt: skip
    rows += [{"what": "free", "fall": None, "before_s": None}] * 4
    r = q.verdict(rows, [0.9, 0.9, 0.1, 0.9, 0.0, 0.0, 0.0, 0.95], 0.5)
    assert (r["falls"], r["warned"], r["false_alarms"]) == (2, 0.5, 0.25)
    assert r["edge_called_at_s_before"] == {2.0: 0.5, 0.4: 1.0}
