"""The real explorer in a pretend minimap world (devtools/outdoor_map/pretend.py): mistakes found by review, 2026-12-27."""

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2")
sys.path[:0] = [
    str(Path(__file__).resolve().parents[1] / "devtools" / d)
    for d in ("outdoor_map", "pc_control")
]
import memory  # noqa: E402
import pretend  # noqa: E402
import register as rg  # noqa: E402


def _rows(out):
    return [json.loads(x) for x in (out / "steps.jsonl").read_text().splitlines()]


def _keys(path):
    with np.load(path, allow_pickle=False) as z:
        return len(z["at"])


def test_a_target_that_comes_closer_is_not_given_up(tmp_path):
    """No rocks, no water, short steps of 3 pixels: every step comes closer, so the first target must be kept until step 12."""
    w = pretend.World(3, rocks=0)
    w.water[:] = 0
    w.im[(w.im == (170, 120, 40)).all(2)] = (30, 112, 100)
    import explore_live as e

    with pytest.MonkeyPatch.context() as m:
        m.setattr(e, "step_seconds", lambda *_: 1.5)
        pretend.run(w, tmp_path / "o", steps=11)
    rows = _rows(tmp_path / "o")
    assert len({tuple(r["target"]) for r in rows}) == 1, [r["target"] for r in rows]


def test_a_place_not_recognised_never_overwrites_the_old_map(tmp_path):
    mem = tmp_path / "m" / "area"
    pretend.run(pretend.World(1), tmp_path / "a", steps=12, memory=mem)
    keys, path = (
        _keys(mem.with_suffix(".npz")),
        len(memory.load_state(mem.with_suffix(".json"))[0]),
    )
    pretend.run(
        pretend.World(2), tmp_path / "b", steps=3, memory=mem
    )  # another area: not found in the memory
    files = sorted(mem.parent.glob("*.npz"))
    assert max(_keys(f) for f in files) >= keys, "the map of the first area is gone"
    assert max(len(memory.load_state(f.with_suffix(".json"))[0]) for f in files) >= path


def test_a_known_place_far_from_the_last_one_is_found_again(tmp_path):
    """The second run starts where the first one started, far from where it ended."""
    mem = tmp_path / "m" / "area"
    w = pretend.World(1)
    start = w.pos.copy()
    s = pretend.run(w, tmp_path / "a", steps=40, memory=mem)
    assert s["farthest_px"] > 100
    pretend.run(pretend.World(1, start=start), tmp_path / "b", steps=1, memory=mem)
    at = _rows(tmp_path / "b")[0]["at"]
    before = len(_rows(tmp_path / "a"))
    old = memory.load_state(mem.with_suffix(".json"))[0]
    assert len(old) > before, "the first run's path is not in the memory any more"
    assert np.hypot(*at) < 15  # one step from the start, in the frame of the first run


def test_the_gap_between_two_runs_is_not_counted_as_walked(tmp_path):
    mem = tmp_path / "m" / "area"
    w = pretend.World(1)
    start = w.pos.copy()
    pretend.run(w, tmp_path / "a", steps=6, memory=mem)
    end = np.array(_rows(tmp_path / "a")[-1]["at"])
    pretend.run(pretend.World(1, start=start), tmp_path / "b", steps=1, memory=mem)
    b = np.array(_rows(tmp_path / "b")[-1]["at"])
    path, starts = (
        memory.load_state(mem.with_suffix(".json"))[0],
        memory.load_starts(mem.with_suffix(".json")),
    )
    runs = [path[i:j] for i, j in zip(starts, starts[1:] + [len(path)])]
    assert len(runs) == 2
    longest = max(np.linalg.norm(q - p) for r in runs for p, q in zip(r, r[1:]))
    assert np.linalg.norm(end - b) > 20 and longest < 20, (
        "a jump from the end of run 1 to the start of run 2 is stored as a walk"
    )


def test_step_mode_cannot_mistake_a_hidden_hud_for_a_rock(tmp_path, monkeypatch):
    import explore_live as e

    w = pretend.World(1)
    w.guard = False  # the first step completes, then both displays disappear
    monkeypatch.setattr(e, "health", lambda *_: None if w.sent else 1.0)
    monkeypatch.setattr(e, "normal", lambda *_: 0.0)
    result = pretend.run(w, tmp_path, steps=3)
    assert result["stopped"] == "health cannot be read"
    assert [act for act, _ in w.sent] == ["hold"]


def test_one_unreadable_minimap_does_not_end_the_run(tmp_path, monkeypatch):
    """The picture after step 4 cannot be matched. The explorer looks again, or goes one step back, and carries on."""
    real, n = memory.Localizer.locate, []

    def locate(self, seen, *a, **k):
        n.append(1)
        return None if len(n) in (4, 5) else real(self, seen, *a, **k)

    monkeypatch.setattr(memory.Localizer, "locate", locate)
    w = pretend.World(1)
    start = w.pos.copy()
    s = pretend.run(w, tmp_path / "o", steps=12)
    assert s["stopped"] == "all steps done", s["stopped"]
    at = np.array(_rows(tmp_path / "o")[-1]["at"])
    assert np.linalg.norm((w.pos - start) - at) < 4  # and it still knows where it is


def test_really_lost_still_stops(tmp_path, monkeypatch):
    real, n = memory.Localizer.locate, []

    def locate(self, seen, *a, **k):
        n.append(1)
        return None if len(n) >= 4 else real(self, seen, *a, **k)

    monkeypatch.setattr(memory.Localizer, "locate", locate)
    s = pretend.run(pretend.World(1), tmp_path / "o", steps=12)
    assert "lost" in s["stopped"] and s["steps"] <= 5


def test_a_long_walk_does_not_forget_where_it_began():
    import register as rg

    loc = memory.Localizer(rg.Look(np.zeros((0, 2), np.float32), None))
    for i in range(1, 700):
        loc._keep(rg.Look(np.zeros((0, 2), np.float32), None), np.array([7.0 * i, 0.0]))
    at = np.array([k[1][0] for k in loc.keys])
    assert len(loc.keys) <= loc.most and at.min() == 0 and at.max() == 7.0 * 699
    assert (
        np.diff(np.sort(at)).max() <= 7.0 * 8
    )  # thinned evenly: no long piece without a picture


def test_saved_pictures_are_small_and_exact(tmp_path):
    import register as rg

    w = pretend.World(1)
    look = rg.look(w.crop())
    memory.Localizer(look).save(tmp_path / "m.npz")
    back = memory.Localizer.load(tmp_path / "m.npz").keys[0][0]
    assert np.array_equal(back.des, look.des) and back.des.dtype == np.float32
    with np.load(tmp_path / "m.npz", allow_pickle=False) as z:
        assert z["des"].dtype == np.uint8


def test_a_wrong_camera_reading_is_noticed_and_corrected(tmp_path):
    """Every reading is 90 degrees off: without the correction the explorer only walks around near its start."""
    s = pretend.run(pretend.World(102), tmp_path / "o", steps=30, offset=90)
    assert s["farthest_px"] > 120, s
    assert abs(_rows(tmp_path / "o")[-1]["camera_fix"] + 90) <= 15


def test_the_compass_leaves_a_right_or_unsure_reading_alone():
    c = memory.Compass()
    for went in (3, 357, 5, 354):  # small differences: eight key ways are never exact
        c.add(0, 0, went)
    assert c.fix() == 0
    c = memory.Compass()
    for went in (50, 310, 40, 300, 20):  # off, but every time another way
        c.add(0, 0, went)
    assert c.fix() == 0
    c = memory.Compass()
    for key, cam in ((0, 350), (90, 10), (45, 0)):  # 60 degrees off, also across north
        c.add(key, cam, (key + cam + 60) % 360)
    assert c.fix() == 60


def test_the_pretend_helper_lets_go_like_the_real_one():
    w, asked = pretend.World(3, rocks=0), []
    a = w.pos.copy()
    r = w.send("hold", keys="w", seconds=4.0, why="explore: walk 0 degrees", watch=lambda: "health went down" if asked.append(1) or len(asked) == 5 else "")  # fmt: skip
    assert r["let_go"] == "health went down" and r["seconds"] == 0.5
    assert abs(np.linalg.norm(w.pos - a) - 0.5 * pretend.SPEED) < 0.1
    assert w.send("hold", keys="w", seconds=1.0)["seconds"] == 1.0


def test_driven_keys_walk_on_during_looks_and_run_out_by_themselves():
    w = pretend.World(3, rocks=0)
    a = w.pos.copy()
    for _ in range(
        5
    ):  # renewed in time: walks without stopping while the program looks
        assert w.send("drive", keys=["w"], seconds=1.0, why="explore")["ok"]
        w.t += 0.4
    assert w.ran_out == 0 and w.driven == pytest.approx(5 * (0.4 + pretend.ANSWER))
    assert np.linalg.norm(w.pos - a) > 0.95 * w.driven * pretend.SPEED
    w.send("drive", keys="w+d", seconds=9)
    b, before = w.pos.copy(), w.driven
    w.t += 10  # nobody renews: at most 1.5 s, whatever was asked
    assert w.ran_out == 1 and not w.held and w.driven - before <= 1.5
    assert np.linalg.norm(w.pos - b) <= 1.5 * pretend.SPEED + 1e-6


def test_driven_keys_are_let_go_by_other_steps_no_keys_and_another_window():
    w = pretend.World(3, rocks=0)
    w.send("drive", keys=["w"])
    w.send("key", name="x")
    assert not w.held
    w.send("drive", keys=["w"])
    assert w.send("drive", keys=[])["ok"] and not w.held
    w.send("drive", keys=["w"])
    w.other_window()
    assert not w.send("drive", keys=["w"])["ok"]  # told once, like the real helper
    assert w.send("drive", keys=["w"])["ok"]


def test_the_pretend_drive_limit_is_the_real_one():
    src = (Path(pretend.__file__).parents[1] / "pc_control" / "host.py").read_text()
    assert re.search(r"LONGEST_DRIVE = \(?\s*([\d.]+)", src).group(1) == str(pretend.LONGEST_DRIVE)  # fmt: skip


_DRIVE = Path(pretend.__file__).with_name("drive_explore.py")


@pytest.mark.skipif(not _DRIVE.exists(), reason="drive_explore.py is not in this checkout")  # fmt: skip
def test_the_walking_explorer_runs_here_and_the_keys_never_run_out(tmp_path):
    w = pretend.World(202)
    s = pretend.run_walking(w, tmp_path / "o", seconds=20)
    assert s["stopped"] == "time is up" and s["ran_out"] == 0 and not w.held
    assert w.driven > 18  # it walks nearly all the time
    assert s["place_error_px"] < 3


def _known(seed=702):
    """A map with a few key pictures around one spot, and the world to look from."""
    w = pretend.World(seed)
    c = w.pos.copy()
    loc = memory.Localizer(rg.look(w.crop()))
    for d in ((8, 0), (-8, 0), (0, 8), (0, -8)):
        w.pos = c + d
        loc.keys.append((rg.look(w.crop()), np.array(d, float)))
    return w, c, loc


def test_close_to_the_last_place_less_proof_is_enough_but_never_elsewhere(monkeypatch):
    monkeypatch.setattr(rg, "match", lambda *a, **k: None)  # the full proof is never reached  # fmt: skip
    w, c, loc = _known()
    w.pos = c + (3, 2)
    seen = rg.look(w.crop())
    assert loc.locate(seen) is None  # only when asked for
    at = loc.locate(seen, near=6.0)
    assert at is not None and np.hypot(*(at - (3, 2))) < 1.5
    loc.pos = np.array([30.0, 0])  # it cannot have come here from there
    assert loc.locate(seen, near=6.0) is None
    loc.pos = np.zeros(2)
    w.pos = c + (150, -120)  # another place on the same map
    assert loc.locate(rg.look(w.crop()), near=6.0) is None


def test_what_stands_still_on_the_screen_is_no_proof(monkeypatch):
    """The ring and the view cone fit every key picture without a move: once they pulled the place 8 pixels off."""
    monkeypatch.setattr(rg, "match", lambda *a, **k: None)
    _, _, loc = _known()
    look = loc.keys[1][0]
    loc.keys = loc.keys[
        1:2
    ]  # the same marks at the same spots of the screen, one key picture only
    loc.pos = np.array([8.0, 0])
    assert loc.locate(look, near=6.0) is None


def test_the_mouse_turns_the_camera_and_facing_is_measured():
    w = pretend.World(3, rocks=0, lakes=0)
    w.send("drive", keys=["d"], seconds=1.0)  # walks to the side of the camera
    w.t += 0.5
    assert w.facing() == 0.0 and w.held == "d"
    w.send("mouse", dx=13 * 90, dy=0)
    assert 70 < w.cam < 110 and w.held == ""  # a step of its own lets go of the keys
    cam = w.cam
    w.send("drive", keys=["w"], seconds=1.0, turn=-13 * 45)
    assert w.held == "w" and 30 < cam - w.cam < 60  # turned while the keys stay down
    w.t += 0.8
    assert 0.3 < w.facing() < 1 and w.turned > 100
