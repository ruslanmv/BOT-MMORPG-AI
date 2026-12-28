"""Pictures of chests that label themselves: the right place in the picture, and nothing written when it was out of view."""

import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "chest_eyes"))
import looks as lk  # noqa: E402

FULL = np.zeros((90, 160, 3), np.uint8)


def rows(k):
    return [json.loads(x) for x in k.log.read_text().splitlines()] if k.log.exists() else []  # fmt: skip


def test_way_and_picture_place_fit_together():
    assert lk.way_to((0, 0), (0, -5)) == 0 and lk.way_to((0, 0), (5, 0)) == 90
    assert lk.across(10, 10, 90) == 0.5 and lk.across(200, 10, 90) is None
    assert lk.across(350, 10, 90) < 0.5 < lk.across(30, 10, 90)  # over north, too
    for way in range(0, 360, 7):
        for cam in range(0, 360, 31):
            x = lk.across(way, cam, 80)
            assert x is None or abs(lk.turn(lk.way_of(x, cam, 80), way)) < 1e-6


def test_the_looks_before_a_chest_are_labelled(tmp_path):
    with pytest.raises(ValueError, match="private"):
        lk.Looks(tmp_path, "a", 90)
    k = lk.Looks(tmp_path / ".dev-data", "a", 90)
    for t in range(12):  # walks north to a chest at (0, -24), looks away once
        k.look(t, FULL, 180 if t == 3 else 0, (0, -2 * t))
    assert (
        k.found("chest", 12, (0, -24)) == 10
    )  # not the look away, not the one 2 px in front of it
    r = rows(k)
    assert {x["label"] for x in r} == {"chest"} and all(x["x"] == 0.5 for x in r)
    assert r[0]["away"] == 24 and r[-1]["err"] > r[0]["err"]  # near: less sure where
    assert k.found("chest", 13, (1, -25)) == 0  # the same chest


def test_none_only_far_from_every_find(tmp_path):
    k = lk.Looks(tmp_path / ".dev-data", "a", 90, none_each=4)
    for t in range(200):
        k.look(t, FULL, 0, (t, 0))
    k.found("chest", 200, (200, 0))
    k.close()
    none = [x for x in rows(k) if x["label"] == "none"]
    assert 0 < len(none) <= 4 and all(x["t"] < 140 for x in none)


def test_a_minute_of_looks_and_no_more(tmp_path):
    k = lk.Looks(tmp_path / ".dev-data", "a", 90)
    for t in range(500):
        k.look(t * 0.3, FULL, 0, (0, 0))
    assert len(k.kept) <= lk.KEEP_S / lk.EVERY_S + 1


def test_network_columns_loss_and_score():
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    import chest_net as cn

    m = cn.ChestNet().eval()
    assert m(torch.zeros((2, 3, 256, 640), dtype=torch.uint8)).shape == (2, cn.COLS)
    may = torch.zeros(2, cn.COLS)
    may[0, 4:7] = 1
    there = torch.tensor([True, False])
    good, bad = torch.full((2, cn.COLS), -6.0), torch.full((2, cn.COLS), -6.0)
    good[0, 5], bad[0, 12] = 6.0, 6.0
    assert cn.loss_of(good, may, there) < 0.1 < 3 < cn.loss_of(bad, may, there)
    p = np.zeros((3, cn.COLS))
    p[0, 8] = p[2, 0] = 1
    rows = [{"cam": 0, "seen": [{"way": 0, "metres": 12}]}, {"cam": 0, "seen": [{"way": 20, "metres": 12}, {"way": 180, "metres": 9}]}, {"cam": 0, "seen": []}]  # fmt: skip
    assert cn.score(p, rows, 0.5, 100) == {"chests": 2, "pointed_at": 0.5, "pictures_without": 1, "false": 1.0}  # fmt: skip


def test_joined_chest_networks_are_the_mean(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    import chest_net as cn

    a, b = cn.ChestNet().eval(), cn.ChestNet(scale=1.5).eval()
    x = torch.randint(0, 255, (2, 3, 256, 640), dtype=torch.uint8)
    f = tmp_path / "j.pt"
    torch.save(
        {
            "joined": [{"state": m.state_dict(), "scale": m.scale} for m in (a, b)],
            "limit": 0.4,
        },
        f,
    )
    models, limit = cn.load(f)
    assert limit == 0.4 and np.allclose(cn.together(models, x), (cn.judge(a, x) + cn.judge(b, x)) / 2, atol=1e-5)  # fmt: skip


def test_pieces_keep_the_whole_stretch_of_a_chest():
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    import chest_net as cn

    g = torch.Generator().manual_seed(0)
    x = torch.zeros((30, 3, 256, 640), dtype=torch.uint8)
    may = torch.zeros(30, cn.COLS)
    may[:10, 13:16] = 1
    may[10:20, 2:14] = 1  # wider than the piece: no promise
    x[:10, :, :, 13 * 40 : 16 * 40] = 200
    there = torch.arange(30) < 20
    a, m, t = cn.pieces(x, may, there, 8, g)
    assert a.shape == (30, 3, 256, 320) and t.tolist() == [True] * 10 + [False] * 20
    assert (m[:10].sum(1) == 3).all()
    assert ((a[:10, 0, 0].reshape(10, 8, 40).float().mean(2) == 200) == (m[:10] == 1)).all()  # fmt: skip


def test_chest_advice_has_a_way_and_stays_off_without_a_test(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    import chest_advice as ca
    import chest_net as cn

    f = tmp_path / "n.pt"
    torch.save({"state": cn.ChestNet().state_dict(), "limit": 0.5, "top": 0}, f)
    eyes = ca.ChestAdvice(f, fov=81)
    r = eyes.advice(np.random.default_rng(0).integers(0, 255, (720, 1280, 3), np.uint8))
    assert set(r) == {"chest", "says_chest", "way"} and abs(r["way"]) <= 40.5
    assert eyes.advice(np.zeros((720, 1280, 3), np.uint8)) is None
    assert eyes.advice(None) is None
    eyes.models = [None]
    for col, way in ((0, -39), (15, 39)):
        p = np.zeros((1, 16), np.float32)
        p[0, col] = 0.9
        cn_together, cn.together = cn.together, lambda *_a, p=p: p
        try:
            a = eyes.advice(np.random.default_rng(0).integers(0, 255, (720, 1280, 3), np.uint8))  # fmt: skip
        finally:
            cn.together = cn_together
        assert a["says_chest"] and abs(a["way"] - way) < 2
    p = tmp_path / "passed.json"
    assert not ca.allowed(f, p)
    p.write_text('{"pass": true, "weights_sha256": "other"}')
    assert not ca.allowed(f, p)


def test_a_chest_above_the_picture_is_not_a_miss():
    pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    import chest_net as cn
    from luanti_chests import down

    p = np.zeros((1, cn.COLS))
    row = {"cam": 0, "seen": [{"way": 0, "metres": 12, "down": -0.1}]}
    n = cn.score(p, [row], 0.5, 100)
    assert n["chests"] == 0 and n["pictures_without"] == 0
    # straight ahead: level with the eye it is above the middle (she looks a little down), high up it is out of the picture
    assert 0.2 < down({"x": 0, "z": 10, "up": 0}, (0.0, 0.0), 0) < 0.5
    assert down({"x": 0, "z": 10, "up": 7}, (0.0, 0.0), 0) < 0
