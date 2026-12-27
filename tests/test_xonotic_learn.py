"""Clips, training and check of the new Xonotic eyes, on drawn pictures and without the game."""

import importlib
import json
import types

import pytest

np = pytest.importorskip("numpy")
torch = pytest.importorskip("torch")
from devtools.xonotic_fighter.temporal import clips as cl  # noqa: E402
from devtools.xonotic_fighter.temporal import learn as le  # noqa: E402
from devtools.xonotic_fighter.temporal.vision import ArenaVision, Prediction  # noqa: E402


def drawn(n=48, seed=0):
    rng = np.random.default_rng(seed)
    pics, rows, boxes = np.full((n, 180, 320, 3), 50, np.uint8), np.zeros((n, 9)), []
    for i in range(n):
        own, side, x = i // 24 % 2, int(rng.integers(2)), int(rng.integers(20, 270))
        pics[i, 150:, :, 0 if own == 0 else 2] = 200
        pics[i, 60:120, x : x + 28, 0 if side == 0 else 2] = 230
        boxes.append([[side, 3, x / 320, 1 / 3, (x + 28) / 320, 2 / 3]])
        rows[i] = [i * 0.1, i * 0.1, i, 0, own, 1, 0, 0, 100]
    return {"name": "drawn", "pictures": pics, "rows": rows, "boxes": boxes}


def test_the_training_target_can_be_read_back():
    boxes = [[0, 1, 0.2, 0.3, 0.3, 0.7], [1, 2, 0.7, 0.45, 0.74, 0.6], [1, 3, 0.5, 0.5, 0.503, 0.51]]  # fmt: skip
    near, side, place, care = le.target(boxes, True)
    raw = torch.zeros(7, le.GH, le.GW)
    raw[0] = torch.logit(torch.from_numpy(near).clamp(1e-4, 1 - 1e-4))
    raw[1], raw[2] = (
        torch.from_numpy((side == 0) * 9.0),
        torch.from_numpy((side == 1) * 9.0),
    )
    raw[3:7] = torch.logit(torch.from_numpy(place).clamp(1e-4, 1 - 1e-4))
    seen = sorted(
        (d for d in le.decode(raw, own_team=1) if d.confidence > 0.9), key=lambda d: d.x
    )
    assert [round(d.enemy) for d in seen] == [1, 0]
    assert abs(seen[0].x - 0.25) < 0.005 and abs(seen[0].h - 0.4) < 0.01
    assert (
        abs(seen[1].y - 0.525) < 0.005 and care.sum() < care.size
    )  # the tiny one: not judged


def test_no_piece_goes_from_one_life_into_the_next():
    c = drawn(48)
    c["rows"][20:24, le.SCREEN] = 1  # dead, then alive again at 24
    c["rows"][40:, le.STAMP] += 5  # a pause
    starts = le.sequences(c, 16)
    assert starts and all(
        not (i < 24 <= i + 15) and not (i < 40 <= i + 15) for i in starts
    )


def test_training_learns_drawn_fighters_and_goes_on_after_a_stop(tmp_path, monkeypatch):
    for k, v in {"begin": lambda *a: None, "power": lambda: (100, 2), "unsafe": lambda *a: None, "Breather": lambda: lambda: None,
                 "threads": lambda: 2}.items():  # fmt: skip
        monkeypatch.setattr(le.gentle, k, v)
    c = drawn()
    np.savez_compressed(tmp_path / "a.npz", pictures=c["pictures"], rows=c["rows"], boxes=np.array(json.dumps(c["boxes"])))  # fmt: skip
    a = types.SimpleNamespace(knowing=False, big=False, strong=False, what="spatial", data=tmp_path, out=tmp_path, start=None, epochs=2, steps=3, seed=0)  # fmt: skip
    before = float(le.losses(ArenaVision(), le.batch([c], [(0, i) for i in range(8)], 1, np.random.default_rng(0), "cpu"), False).detach())  # fmt: skip
    le.train(a)
    assert torch.load(tmp_path / "spatial.training.pt", weights_only=True)["epoch"] == 2
    a.epochs = 3
    le.train(a)  # goes on with epoch 3
    s = torch.load(tmp_path / "spatial.training.pt", weights_only=True)
    assert s["epoch"] == 3
    net = ArenaVision()
    net.load_state_dict(s["net"])
    after = float(le.losses(net, le.batch([c], [(0, i) for i in range(8)], 1, np.random.default_rng(0), "cpu"), False).detach())  # fmt: skip
    assert after < before
    a.what, a.start, a.epochs, a.steps = "temporal", tmp_path / "spatial.pt", 1, 1
    le.train(a)
    assert (tmp_path / "temporal.pt").exists()


def test_an_ally_taken_for_an_enemy_is_counted():
    c = drawn(2)
    c["boxes"] = [[[0, 1, 0.4, 0.3, 0.6, 0.7]]] * 2  # we are red: an ally in the middle

    def net(x, motion, state, temporal):
        raw = torch.full((1, 7, le.GH, le.GW), -9.0)
        raw[0, 0, 22, 40], raw[0, 2, 22, 40] = 9.0, 9.0  # "a blue one", so an enemy
        raw[0, 5:, 22, 40] = -1.0
        return Prediction(torch.tensor([[9.0, 0, 0, 0]]), torch.tensor([[9.0, 0, 0]]), raw, raw, torch.zeros(1, 32, 12, 20))  # fmt: skip

    r = le.check(net, [c], True)
    assert (
        r["wrong_side"] == 2
        and r["ally_recall"] == 0
        and r["ally_in_the_middle_missed"] == [2, 2]
    )
    assert r["enemy_precision"] == 0 and r["screen_right"] == 1


def test_what_the_picture_shows_and_usable_labels():
    def me(**k):
        return types.SimpleNamespace(knowing=False, big=False, strong=False, **{"playing": True, "dead": False, "team": 14, "yaw": 0.0, "pitch": 0.0, **k})  # fmt: skip

    assert (
        cl.screen_of(me(), False) == cl.LIVE
        and cl.screen_of(me(dead=True), False) == cl.DEAD
    )
    assert (
        cl.screen_of(me(dead=True), True) == cl.TABLE
        and cl.screen_of(None, False) == cl.OTHER
    )
    assert cl.usable(me(yaw=179.5), me(yaw=-179.5)) and not cl.usable(me(), me(yaw=9))
    assert not cl.usable(me(dead=True), me())


def test_the_first_eyes_are_counted_by_the_same_check():
    c = drawn(48)

    def perfect(pic):  # finds the drawn fighter and knows our side from the lower edge
        own = 0 if pic[170, 0, 0] == 200 else 1
        side = 0 if (pic[90, :, 0] == 230).any() else 1
        xs = np.flatnonzero(pic[90, :, 0 if side == 0 else 2] == 230)
        return [le.fighter.Seen(side == own, (xs[0] + xs[-1] + 1) / 640, 0.5, 1 / 3)]

    r = le.check(le.OldEyes(perfect), [c], False)
    assert r["enemy_recall"] == r["ally_recall"] == r["enemy_precision"] == 1.0
    assert r["wrong_side"] == 0 and r["screen_right"] is None


def test_old_pictures_get_the_boxes_of_their_own_moment():
    n, late = 120, 2  # the pictures show what was there two steps (0.2 s) before
    pics, rows, boxes = np.full((n, 180, 320, 3), 50, np.uint8), np.zeros((n, 9)), []
    for i in range(n):
        rows[i] = [i * 0.1, i * 0.1, i, 0, 1, 1, 0, 0, 100]
        x, then = 20 + (i * 9) % 240, 20 + ((i - late) * 9) % 240
        pics[i, 60:120, then : then + 28, 0] = 230
        boxes.append([[0, 3, x / 320, 1 / 3, (x + 28) / 320, 2 / 3]])
    clip = {"name": "late", "pictures": pics, "rows": rows, "boxes": boxes}
    assert abs(le.delay_of(clip) - 0.2) < 0.02
    out = le.align(clip, 0.2)
    left = int(np.flatnonzero(pics[60, 90, :, 0] == 230)[0])
    assert abs(out["boxes"][60][0][2] * 320 - left) < 1 and out["rows"][60, 5] == 1
    assert (
        out["rows"][0, 5] == 0 and rows[0, 5] == 1
    )  # nothing known before the clip; the original stays


def test_no_boxes_where_the_view_was_blocked_but_turning_is_fine():
    c = drawn(48)
    c["rows"][20, 3], c["rows"][35, 6] = 1, 100
    good = le.align(c, 0.05)["rows"][:, 5]
    assert not good[20] and not good[21] and good[35:40].all() and good[10]


def test_the_first_eyes_get_the_same_lessons(tmp_path):
    import json

    c = drawn(48)
    c["rows"][5, 5] = 0
    assert le.for_first_eyes([c], tmp_path) == 47
    with np.load(tmp_path / "drawn.npz", allow_pickle=False) as z:
        labels = json.loads(str(z["labels"]))
        assert len(z["pictures"]) == len(labels) == 47
    ally, left = labels[0][0][0], labels[0][0][1]
    assert (
        ally == int(c["boxes"][0][0][0] == c["rows"][0, 4])
        and left == c["boxes"][0][0][2]
    )


def test_the_two_sheets_never_mix_play_and_blocked_pictures(tmp_path):
    pytest.importorskip("PIL")
    sh = importlib.import_module("devtools.xonotic_fighter.temporal.sheets")
    c = drawn(48)
    c["rows"][10:14, 3], c["rows"][10:14, 5] = 1, 0
    c["rows"][20:22, 3], c["rows"][20:22, 5] = 2, 0
    live, blocked = sh.choose(c)
    assert len(live) == 12 and not set(live) & set(range(10, 14)) and blocked == [10, 11, 12, 13, 20, 21]  # fmt: skip
    assert sh.sheet(c, live, True).size == (1920, 810)


def test_zoomed_pictures_keep_their_boxes_on_the_fighter():
    pics = np.zeros((1, 180, 320, 3), np.uint8)
    pics[0, 80:100, 150:170] = 255
    box = [[[0, 1, 150 / 320, 80 / 180, 170 / 320, 100 / 180]]]
    kept = 0
    for seed in range(30):
        out, boxes = le.zoom(pics, box, np.random.default_rng(seed))
        assert out.shape == pics.shape
        for b in boxes[0]:
            kept += 1
            x, y = int((b[2] + b[4]) / 2 * 320), int((b[3] + b[5]) / 2 * 180)
            assert out[0, min(y, 179), min(x, 319), 0] > 200
    assert kept > 15


def test_the_eyes_that_know_pictures_train_and_load_again():
    from devtools.xonotic_fighter.temporal.vision import KnowingVision, load_eyes

    net = KnowingVision()
    out = net(torch.zeros(1, 3, 180, 320), torch.zeros(1, 3), temporal=False)
    assert out.local.shape == (1, 7, 45, 80) and out.screen.shape == (1, 4)
    assert all(
        v.is_floating_point() for v in net.state_dict().values()
    )  # the averaged weights need that
    assert isinstance(load_eyes(net.state_dict()), KnowingVision)
    assert not isinstance(load_eyes(ArenaVision().state_dict()), KnowingVision)


def test_the_eyes_that_look_at_twice_the_size_keep_the_same_squares():
    from devtools.xonotic_fighter.temporal.vision import KnowingVision, load_eyes

    net = KnowingVision(big=True)
    out = net(torch.zeros(1, 3, 180, 320), torch.zeros(1, 3), None, temporal=True)
    assert out.fused.shape == (1, 7, 45, 80)
    assert out.memory.shape == ArenaVision()(torch.zeros(1, 3, 180, 320), torch.zeros(1, 3), None).memory.shape  # fmt: skip
    assert load_eyes(net.state_dict()).big
    older = {k: v for k, v in KnowingVision().state_dict().items() if k != "size"}
    assert not load_eyes(older).big  # weights from before there were two sizes


def test_the_heat_limit_only_gets_stricter_and_the_threads_can_move(monkeypatch):
    g = le.gentle
    monkeypatch.setattr(g.os, "cpu_count", lambda: 32)
    monkeypatch.setenv("BOTMMO_GPU_WARM_C", "66")
    assert g.warm_mark() == 66
    monkeypatch.setenv("BOTMMO_GPU_WARM_C", "90")
    assert g.warm_mark() == g.GPU_WARM_C
    monkeypatch.setenv("BOTMMO_FIRST_THREAD", "16")
    assert g.first_thread(8) == 16
    monkeypatch.setenv("BOTMMO_FIRST_THREAD", "30")
    assert g.first_thread(8) == 0  # would run past the last thread
