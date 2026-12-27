"""Labels from the walk (devtools/outdoor_obstacles): checked against the truth of the pretend world."""

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(ROOT / d) for d in ("outdoor_map", "pc_control", "outdoor_obstacles")]  # fmt: skip
import check  # noqa: E402
import detect  # noqa: E402
import pretend  # noqa: E402
import tries as T  # noqa: E402

FULL = np.full((108, 192, 3), 90, np.uint8)


def _new(tmp_path, name="a"):
    return T.Tries(tmp_path / ".dev-data" / name)


def _rows(t):
    return [json.loads(x) for x in t.log.read_text().splitlines()] if t.log.exists() else []  # fmt: skip


def _north(t, seconds, speed=2.0, keys="w", start=0.0, y=0.0, **k):
    for i in range(int(seconds / 0.4) + 1):
        t.look(start + i * 0.4, FULL, keys, 0, (0, y - speed * i * 0.4), **k)


def test_open_needs_a_real_walk(tmp_path):
    t = _new(tmp_path)
    _north(t, 1.2)
    t.close()
    assert not _rows(t)  # too short: no label, not "blocked"
    _north(t, 6, start=10)
    t.close()
    assert {r["label"] for r in _rows(t)} == {"open"}


def test_blocked_climb_and_water(tmp_path):
    t = _new(tmp_path, "blocked")
    _north(t, 1.2)
    for k in range(4):  # walks 2.4 pixels, then stands
        t.look(1.6 + 0.35 * k, FULL, "w", 0, (0, -2.4), stuck=k == 3)
    assert {r["label"] for r in _rows(t)} == {"blocked"}
    t = _new(tmp_path, "shaky")
    _north(t, 1.2)
    t.look(1.6, FULL, "w", 0, (0, -2.4), stuck=True)  # it walked until now: not sure
    t.close()
    assert not _rows(t)
    t = _new(tmp_path, "climb")
    _north(t, 0.8)
    t.look(1.2, FULL, "w", 0, (0, -2), walking=False)
    assert not _rows(t)  # one flash says nothing
    t.look(1.6, FULL, None, 0, (0, -2), walking=False)
    assert {r["label"] for r in _rows(t)} == {"climb"}
    t = _new(tmp_path, "water")
    t.look(0, FULL, "w", 0, (0, 0), water=0.5)
    assert [r["label"] for r in _rows(t)] == ["water"]


def test_a_wall_right_after_a_turn_is_not_believed(tmp_path):
    t = _new(tmp_path)
    _north(t, 2, keys="s")
    _north(t, 0.8, start=2.4)
    t.look(
        3.6, FULL, "w", 0, (0, -2), stuck=True, wall=True
    )  # two looks before it still walked
    t.close()
    assert not _rows(t)


def test_no_label_for_what_the_picture_does_not_show(tmp_path):
    t = _new(tmp_path)
    for keys in ("s", "a", "d", "s+a", None):
        _north(t, 6, keys=keys)
    t.look(100, FULL, "w", 0, (0, 0))
    t.look(
        100.4, FULL, "w", 60, (0, -9)
    )  # the camera turned: still open, it walked there before
    t.look(110, FULL, "w", 0, (0, 0))
    t.look(110.4, FULL, "w+d", 0, (0, -1))  # another way before anything was sure
    t.look(120, FULL, "w", 0, (0, 0))
    t.drop()  # a fight
    t.look(130, FULL, "w", 0, (0, 0))
    t.look(131, FULL, "w", 0, (6, -4))  # slid along something
    t.close()
    assert [r["t"] for r in _rows(t)] == [100]


def test_pictures_stay_in_the_private_folder(tmp_path):
    with pytest.raises(ValueError, match="private"):
        T.Tries(tmp_path / "docs")


def _walk(seed, out, seconds=150):
    """A walker that goes anywhere among many rocks, with the explorer's own stuck check and a shaky position."""
    w, dice, t = (
        pretend.World(seed, rocks=500, lakes=0),
        np.random.default_rng(seed),
        T.Tries(out),
    )
    walk, keys, truth, until = detect.Walk(), None, {}, 0.0
    while w.t < seconds:
        pos = w.pos + dice.normal(0, 0.25, 2)
        scene = np.full((54, 96, 3), 0, np.uint8) + (np.round(w.pos * 40).astype(int).sum() % 200).astype(np.uint8)  # fmt: skip
        if keys:
            walk.add(w.t, pos, scene)
        seen = walk.judge()
        truth[round(w.t, 2)] = (w.pos.copy(), w.cam)
        t.look(w.t, FULL, keys, w.cam, pos, stuck=seen["stuck"], wall=seen["wall"])
        if w.t >= until or seen["stuck"]:
            keys = str(dice.choice(["w", "w", "w+a", "w+d", "s"]))
            until = w.t + dice.uniform(2, 7)
            walk.reset()
        w.send("drive", keys=keys, seconds=1.2)
        w.t += 0.35
    counts = t.close()
    good = {"open": [0, 0], "blocked": [0, 0]}
    for r in _rows(t):
        p, cam = truth[r["t"]]
        way = math.radians(cam + r["rel"])
        d = np.array([math.sin(way), -math.cos(way)])
        gap = next((k / 4 for k in range(60) if not w.free(p + d * k / 4)), 99)
        good[r["label"]][0] += gap >= 2.5 if r["label"] == "open" else gap <= 5.5
        good[r["label"]][1] += 1
    return counts, good


def test_labels_agree_with_the_truth_of_the_pretend_world(tmp_path):
    n = {"open": [0, 0], "blocked": [0, 0]}
    for seed in (241, 311, 312, 313):
        _, good = _walk(seed, tmp_path / ".dev-data" / str(seed))
        for k, (a, b) in good.items():
            n[k][0], n[k][1] = n[k][0] + a, n[k][1] + b
    print(n)
    assert n["open"][1] >= 60 and n["blocked"][1] >= 15
    assert n["open"][0] / n["open"][1] >= 0.95 and n["blocked"][0] / n["blocked"][1] >= 0.9, n  # fmt: skip


def test_the_checker_counts_and_finds_broken_files(tmp_path):
    t = _new(tmp_path)
    _north(t, 60)
    t.look(100, FULL, "w", 0, (0, 0), water=0.5)
    t.close()
    rows = check.read([t.out])
    r = check.report(rows)
    assert r["labels"]["water"] == 1 and r["places"] == 3 and not r["ready"] and "pictures" in r["missing"]  # fmt: skip
    check.sheet(rows, tmp_path / "sheet.jpg", each=3)
    assert (tmp_path / "sheet.jpg").stat().st_size > 1000
    Path(rows[0]["path"]).write_bytes(b"x")
    assert check.report(rows)["broken"] == [rows[0]["path"]]


def test_the_network_gives_three_ways_and_the_numbers_are_right():
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    import way_eyes as we

    m = we.WayEyes().eval()
    assert m(torch.zeros((2, 3, we.H, we.W), dtype=torch.uint8)).shape == (2, 3)
    p, shut = np.array([0.9, 0.8, 0.2, 0.1, 0.7]), np.array([1, 1, 0, 0, 0])
    n = we.numbers(p, shut, 0.5)
    assert (n["not_open_found"], n["open_called_not_open"], n["right"], n["auc"]) == (1.0, 0.333, 0.8, 1.0)  # fmt: skip
    assert we.numbers(np.full(5, 0.3), shut, 1.0)["auc"] == 0.5  # knows nothing
    x = torch.zeros((40, 3, we.H, we.W), dtype=torch.uint8)
    x[..., : we.W // 2] = 200  # bright on the left; the way walked is left
    xx, way = we.varied(x, torch.zeros(40, dtype=torch.long), torch.Generator().manual_seed(1))  # fmt: skip
    left = xx[..., : we.W // 2].mean((1, 2, 3)) > xx[..., we.W // 2 :].mean((1, 2, 3))
    assert ((way == 0) == left).all() and 5 < int(left.sum()) < 35  # mirrored together


def test_training_refuses_worlds_that_are_not_complete(tmp_path):
    pytest.importorskip("torch")
    import way_eyes as we

    (tmp_path / "1").mkdir()
    (tmp_path / "1" / "done.json").write_text("{}")
    with pytest.raises(SystemExit, match="2"):
        we.folders(tmp_path, "1-2")


def test_joined_networks_look_twice_and_mirror_the_way(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    import way_eyes as we

    a, b = we.WayEyes().eval(), we.WayEyes(wide=320).eval()
    x = torch.randint(0, 255, (3, 3, 180, 320), dtype=torch.uint8)
    way = torch.tensor([0, 1, 2])
    p = we.together([a, b], x, way)
    assert np.allclose(
        p, we.together([a, b], x.flip(3), 2 - way), atol=1e-5
    )  # left in the mirror is right
    f = tmp_path / "j.pt"
    keep = [{"state": m.state_dict(), "settings": {"wide": m.wide}} for m in (a, b)]
    torch.save({"joined": keep, "limit": 0.5, "blind": [0.1, 0.2, 0.3]}, f)
    again, limit, _ = we.load(f)
    assert limit == 0.5 and np.allclose(p, we.together(again, x, way), atol=1e-5)


def test_advice_is_the_same_network_and_refuses_useless_pictures(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    import advice as ad
    import way_eyes as we

    m, f = we.WayEyes(wide=320).eval(), tmp_path / "w.pt"
    torch.save({"state": m.state_dict(), "settings": {"wide": 320}, "limit": 0.0, "blind": [0, 0, 0]}, f)  # fmt: skip
    eyes = ad.Advice(f)
    full = np.random.default_rng(1).integers(0, 255, (720, 1280, 3), np.uint8)
    r = eyes.advice(full)
    assert set(r) == {"closed", "says_closed", "ways"} and r["says_closed"] is True
    small = ad.cv2.resize(ad.cv2.resize(full, ad.SIZE, interpolation=3), (320, 180), interpolation=3)  # fmt: skip
    x = torch.from_numpy(small[..., ::-1].transpose(2, 0, 1).copy())[None]
    for i, w in enumerate(we.WAYS):
        assert abs(r["ways"][w]["closed"] - we.together([m], x, torch.tensor([i]))[0]) < 1e-3  # fmt: skip
    assert r["closed"] == r["ways"][0]["closed"]
    for bad in (None, full[:, :700], full[..., 0], np.zeros((720, 1280, 3), np.uint8), full[:90, :160]):  # fmt: skip
        assert eyes.advice(bad) is None
