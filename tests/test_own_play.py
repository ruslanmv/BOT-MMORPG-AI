"""The check of the player's own recordings (devtools/own_play): it must catch useless ones before anybody trains."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from bot_mmorpg.plugins.ai_training.dataset import DatasetWriter

FILE = Path(__file__).resolve().parents[1] / "devtools" / "own_play" / "own_play.py"
NAMES = ["key_w", "key_e", "mouse_left"]


def _tool():
    spec = importlib.util.spec_from_file_location("own_play", FILE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _recording(
    data, name, game, *, black=False, keys=True, frozen=False, camera=True, n=120
):
    rng = np.random.default_rng(len(name))
    w = DatasetWriter(
        data / "datasets",
        f"me-{name}",
        purpose="test",
        game_id="g",
        platform_id="p",
        label_classes=["none", "forward"],
        source="test",
    )
    frames = (
        np.zeros((n, 90, 160, 3), np.uint8)
        if black
        else rng.integers(40, 200, (n, 90, 160, 3), dtype=np.uint8)
    )
    if frozen:
        frames[:] = 90
    acts = np.zeros((n, 3), np.uint8)
    acts[:, 0] = 1 if keys else 0
    mouse = np.full((n, 10), 0.5, np.float32)
    if camera:
        mouse[:, 2] = 0.6
    w.add_episode("s01", frames, np.zeros(n, np.int64), provenance="human_recorded", label_mask=np.ones(n, bool),
                  meta={"actions_file": "episodes/s01.actions.npz", "mouse_file": "episodes/s01.mouse.npz"})  # fmt: skip
    np.savez_compressed(w.dir / "episodes" / "s01.actions.npz", actions=acts)
    np.savez_compressed(w.dir / "episodes" / "s01.mouse.npz", mouse=mouse)
    w.manifest["mmorpg_actions"] = {"space": "keys", "actions": NAMES}
    w.manifest["game"] = game
    w.save()


def test_a_good_recording_passes_and_each_kind_of_useless_one_is_named(tmp_path):
    _recording(tmp_path, "good", "My walk")
    _recording(tmp_path, "black", "My walk", black=True)
    _recording(tmp_path, "nokeys", "My walk", keys=False)
    _recording(tmp_path, "menu", "My walk", frozen=True)
    _recording(tmp_path, "pad", "My walk", camera=False)
    _recording(tmp_path, "other", "My farming")  # another lesson: never mixed in
    r = {
        x["id"][3:]: " ".join(x["problems"])
        for x in _tool().check(tmp_path, "my walk")["recordings"]
    }
    assert set(r) == {"good", "black", "nokeys", "menu", "pad"} and r["good"] == ""
    assert "black" in r["black"] and "administrator" in r["nokeys"]
    assert "menu" in r["menu"] and "controller" in r["pad"]


def test_too_little_play_is_not_trained(tmp_path):
    _recording(tmp_path, "good", "My walk")
    t = _tool()
    c = t.check(tmp_path, "My walk")
    assert not c["ready_to_train"] and c["still_needed_minutes"] > 20
    with pytest.raises(SystemExit):
        t.train(tmp_path, "My walk", 1)


def test_the_tool_cannot_press_keys_or_look_at_the_screen():
    text = FILE.read_text(encoding="utf-8")
    for word in (
        "directkeys",
        "run_mine",
        "pynput",
        "SendInput",
        "grab_screen",
        "game_window",
    ):
        assert word not in text


def test_recording_waits_for_the_game_in_front_and_a_held_w():
    import importlib.util
    from types import SimpleNamespace as N

    p = Path(__file__).resolve().parents[1] / "devtools/own_play/record_play.py"
    spec = importlib.util.spec_from_file_location("record_play", p)
    rp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rp)
    now = [0.0]

    def run(title, held, patience=5.0):
        now[0] = 0.0
        return rp.wait_for_player(lambda: N(title=title), "My Game", held, patience,
                                  lambda: now[0], lambda s: now.__setitem__(0, now[0] + s))  # fmt: skip

    assert run("My Game", lambda: True) and 1.0 <= now[0] < 1.2
    assert not run("Chat", lambda: True)  # W typed in another window never starts it
    assert not run("My Game", lambda: False)
    assert not run("My Game", lambda: now[0] % 1 < 0.5)  # short taps are not walking


def test_launcher_refuses_odd_names_and_builds_a_safe_command(tmp_path):
    p = Path(__file__).resolve().parents[1] / "devtools/own_play/launch.py"
    spec = importlib.util.spec_from_file_location("own_play_launch", p)
    la = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(la)
    for bad in ("", 'x" & del', "a;b", "../x", "$(x)"):  # it runs as administrator
        with pytest.raises(ValueError):
            la.recorder_args(bad, "walk", 1, 1, tmp_path, tmp_path / "l")
        with pytest.raises(ValueError):
            la.recorder_args("My Game", bad, 1, 1, tmp_path, tmp_path / "l")
    with pytest.raises(ValueError):
        la.recorder_args("My Game", "walk", 90, 1, tmp_path, tmp_path / "l")
    args = la.recorder_args("My Game", "walk", 10, 4, tmp_path, tmp_path / "l")
    assert args[args.index("--seconds") + 1] == "600" and args[args.index("--times") + 1] == "4"  # fmt: skip
    assert la.lines(tmp_path / "none") == []


def test_standing_still_and_menus_do_not_count_as_play():
    # 2026-12-26: a 6.4 minute recording held 2.9 minutes of walking, and the check had called all of it good
    t = _tool()
    active, cursor = np.zeros(1000, bool), np.zeros(1000, np.uint8)
    active[:400] = True
    cursor[200:220] = 1
    use = t.useful(active, cursor)
    assert use[:190].all() and not use[195:225].any() and use[231:400].all()
    assert not use[421:].any()  # stood still
    assert t.useful(active, np.ones(1000, np.uint8))[:400].all()  # cursor always shown


def _launch():
    p = Path(__file__).resolve().parents[1] / "devtools/own_play/launch.py"
    spec = importlib.util.spec_from_file_location("own_play_launch", p)
    la = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(la)
    return la


def test_training_uses_a_copy_without_the_standing_still(tmp_path):
    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.ai_training import mmorpg_trainer as tr

    _recording(tmp_path, "walk", "My walk", n=300)
    ep = tmp_path / "datasets/me-walk/episodes"
    acts, mouse = np.zeros((300, 3), np.uint8), np.full((300, 10), 0.5, np.float32)
    acts[:100, 0] = 1  # walks 10 s, then stands still for 20 s
    np.savez_compressed(ep / "s01.actions.npz", actions=acts)
    np.savez_compressed(ep / "s01.mouse.npz", mouse=mouse, cursor=np.zeros(300, np.uint8))  # fmt: skip
    before = (ep / "s01.npz").read_bytes()
    root, share = _tool().clean_copy(tmp_path, "me-walk")
    assert (ep / "s01.npz").read_bytes() == before  # the player's own file is untouched
    e = ds.load_manifest(root, "me-walk")["episodes"][0]
    mask = ds.load_episode(root, "me-walk", e)[2]  # the hash fits too
    assert mask[:100].all() and not mask[121:].any() and share == pytest.approx(0.4, abs=0.01)  # fmt: skip
    assert len(tr.load_many(root, [("me-walk", "s01")]).actions) == mask.sum()


def test_one_request_ends_in_a_report_with_or_without_a_model(tmp_path, monkeypatch):
    import json
    import sys
    from types import SimpleNamespace as N

    la = _launch()
    log = la.folder(tmp_path) / "record.jsonl"
    log.write_text('{"phase": "waiting"}\n{"video": "v.mp4", "saved": true}\n{"phase": "finished"}\n')  # fmt: skip
    row = {"id": "me-1", "minutes": 10, "useful_minutes": 9, "problems": [], "notes": []}  # fmt: skip
    c = {"good_minutes": 9, "good_ids": ["me-1"], "recordings": [row], "ready_to_train": False,
         "still_needed_minutes": 16}  # fmt: skip
    open_for = [2]

    def running(_exe):
        open_for[0] -= 1
        return open_for[0] >= 0

    monkeypatch.setitem(sys.modules, "own_play", N(check=lambda d, g: dict(c)))
    monkeypatch.setitem(sys.modules, "record_play", N(running=running))
    ran = []

    def run(cmd, **_):
        assert open_for[0] < 0  # never trains while the game is open
        ran.append(cmd)
        out = '{"epoch": 1}\n' + json.dumps({"passed": False, "folder": "f"}, indent=1)
        return N(returncode=0, stdout=out + "\n", stderr="")

    monkeypatch.setattr(la.subprocess, "run", run)
    text = la.finish_lesson("My walk", "C:/g/game.exe", tmp_path, "py", sleep=lambda s: None).read_text()  # fmt: skip
    assert "No model yet" in text and "16 more" in text and "v.mp4" in text and not ran
    c["ready_to_train"] = True
    text = la.finish_lesson("My walk", "C:/g/game.exe", tmp_path, "py", sleep=lambda s: None).read_text()  # fmt: skip
    assert ran and "did not pass" in text and "does not show that it can walk" in text


def test_only_a_plain_existing_program_is_opened(tmp_path):
    la = _launch()
    for bad in ("game.exe", "C:/no/such.exe", 'C:/a" & del.exe', "C:/x/../y.exe"):
        with pytest.raises(ValueError):
            la.exe_ok(bad)


def test_the_walking_network_gets_the_coming_turn_and_pieces_with_gaps():
    p = Path(__file__).resolve().parents[1] / "devtools/own_play/walk_net.py"
    spec = importlib.util.spec_from_file_location("walk_net", p)
    wn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wn)
    dx = np.zeros(20)
    dx[10] = 1.0
    turn = wn.next_turn(dx)
    assert len(turn) == 20 and turn[6:11] == pytest.approx(0.2) and turn[11:].sum() == 0
    parts = wn.pieces(3000)
    assert len(parts) == 10 and all(b[0] - a[1] >= wn.EDGE for a, b in zip(parts, parts[1:]))  # fmt: skip
