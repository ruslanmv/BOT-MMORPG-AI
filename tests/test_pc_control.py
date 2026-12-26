"""pc_control: AI coders may see and drive game windows only within policy (owner, 2026-12-24; docs/pc-control.md)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


control = _load("pc_control_under_test", "devtools/pc_control/control.py")


def test_policy_refuses_games_that_forbid_bots_and_unlisted_apps(monkeypatch):
    pol = control.load_policy()
    monkeypatch.setenv("BOTMMO_PC_CONTROL", "1")
    for exe in ("Gw2-64.exe", "FortniteClient-Win64-Shipping.exe", "r5apex.exe"):
        for action in ("capture", "input"):
            try:
                control.check(exe, action, pol)
                raise AssertionError(f"{exe} {action} should be refused")
            except control.ControlError as e:
                assert "never list" in str(e)
    for exe in (
        "chrome.exe",
        "slack.exe",
        "explorer.exe",
    ):  # private apps: no screenshots
        try:
            control.check(exe, "capture", pol)
            raise AssertionError(exe)
        except control.ControlError as e:
            assert "private app" in str(e)
    assert control.check("dota2.exe", "input", pol)["game"] == "Dota 2"
    try:
        control.check("sc2_x64.exe", "input", pol)  # capture-only game
        raise AssertionError("sc2 input should be refused")
    except control.ControlError:
        pass


def test_input_stays_off_until_the_owner_switches_it_on(monkeypatch):
    monkeypatch.delenv("BOTMMO_PC_CONTROL", raising=False)
    try:
        control.check("dota2.exe", "input")
        raise AssertionError("input must be off by default")
    except control.ControlError as e:
        assert "BOTMMO_PC_CONTROL=1" in str(e)
    assert control.check("dota2.exe", "capture")


def test_recipes_and_policy_are_valid_json_and_consistent():
    pol = json.loads(
        (ROOT / "devtools/pc_control/policy.json").read_text(encoding="utf-8")
    )
    recipes = json.loads(
        (ROOT / "devtools/pc_control/recipes.json").read_text(encoding="utf-8")
    )
    never = {e.lower() for e in pol["never"]}
    for name, r in recipes.items():
        if name.startswith("_"):
            continue
        assert r["exe"].lower() in {e.lower() for e in pol["input"]}, name
        assert r["exe"].lower() not in never
        assert (
            "FIND MATCH" in r["goal"] or "without" in r["goal"] or "done" in r["goal"]
        )


def test_vision_agent_turns_a_model_reply_into_one_action(monkeypatch, tmp_path):
    from PIL import Image

    png = tmp_path / "shot.png"
    Image.new("RGB", (64, 40), (10, 20, 30)).save(png)
    sys.path.insert(0, str(ROOT / "src"))
    va = _load("vision_agent_under_test", "devtools/pc_control/vision_agent.py")

    class Fake:
        last_served_model = "fake-vision"

        def __init__(self, reply):
            self.reply, self.seen = reply, None

        def chat(self, messages, max_tokens=200):
            self.seen = messages
            return self.reply

    c = Fake('Sure. {"action": "click", "x": 12, "y": 30, "why": "PLAY DOTA"}')
    act = va.ask(c, "start a lobby", [], {"png": str(png)})
    assert act["action"] == "click" and act["x"] == 12
    parts = c.seen[1]["content"]
    assert parts[1]["type"] == "image_url" and parts[1]["image_url"]["url"].startswith(
        "data:image/jpeg;base64,"
    )
    assert va.ask(Fake("no idea"), "g", [], {"png": str(png)})["action"] == "stop"


def test_connector_returns_screenshots_as_images_and_lists_the_tools(tmp_path):
    srv = _load("connector_under_test", "devtools/claude_connector/server.py")
    png = tmp_path / "x.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    content = srv._result_content({"exe": "dota2.exe", "_image_png": str(png)})
    assert [c["type"] for c in content] == ["text", "image"] and content[1][
        "mimeType"
    ] == "image/png"
    for name in (
        "pc_windows",
        "pc_screenshot",
        "pc_click",
        "pc_key",
        "pc_hold",
        "pc_mouse",
        "pc_move_window",
    ):
        assert name in srv.TOOLS


def test_input_record_writes_the_base_mouse_vector_only_while_the_game_is_in_front(
    tmp_path, monkeypatch
):
    np = pytest.importorskip("numpy")
    rec = _load("input_record", "devtools/pc_control/input_record.py")
    assert len(rec.vk_codes()) == len(rec.RECORDED_KEYS) == 43 + len(rec.EXTRA_KEYS)
    assert len(set(rec.vk_codes()[43:])) == len(
        rec.EXTRA_KEYS
    )  # every MMORPG key has its own code
    assert rec.MOUSE_LABELS == [
        "x",
        "y",
        "dx",
        "dy",
        "vx",
        "vy",
        "lmb",
        "rmb",
        "mmb",
        "scroll",
    ]

    class FakeUser32:
        calls = 0

        def GetForegroundWindow(self):
            FakeUser32.calls += 1
            return 7 if FakeUser32.calls % 2 else 99  # in front every other frame

        def GetAsyncKeyState(self, vk):
            return 0x8000 if vk == ord("W") else 0

    class FakeSnap:
        def to_array(self):
            return np.array([0.5, 0.5, 0.1, 0, 0, 0, 1, 0, 0, 0], dtype=np.float32)

    class FakeMouse:
        def start(self):
            pass

        def stop(self):
            pass

        def snapshot(self):
            return FakeSnap()

    monkeypatch.setattr(rec.control, "check", lambda exe, action: {})
    monkeypatch.setattr(rec.control, "_win", lambda: (None, None, FakeUser32()))
    monkeypatch.setattr(rec.control, "_find", lambda exe: {"hwnd": 7})
    monkeypatch.setattr(rec.control, "client_rect", lambda hwnd: [0, 0, 800, 600])
    monkeypatch.setattr(rec.control, "audit", lambda entry: None)
    meta = rec.record(
        "spring.exe", 0.2, tmp_path / "a.inputs.npz", fps=20, mouse_capture=FakeMouse()
    )
    d = np.load(tmp_path / "a.inputs.npz", allow_pickle=False)
    assert d["mouse"].shape[1] == 10 and d["keys"].shape[1] == len(rec.RECORDED_KEYS)
    front, back = d["fg"] == 1, d["fg"] == 0
    assert front.any() and back.any() and meta["frames_in_front"] == int(front.sum())
    assert (d["mouse"][back] == 0).all() and (
        d["keys"][back] == 0
    ).all()  # nothing from other windows
    assert (d["keys"][front][:, rec.RECORDED_KEYS.index("W")] == 1).all()


def test_input_record_refuses_never_list_games(monkeypatch):
    monkeypatch.delenv("BOTMMO_PC_GAMES", raising=False)
    rec = _load("input_record", "devtools/pc_control/input_record.py")
    for exe in ("GenshinImpact.exe", "r5apex.exe"):  # not named by the owner / never
        with pytest.raises(rec.control.ControlError):
            rec.record(exe, 1, Path("x.npz"))


def test_recording_becomes_a_safe_dataset_with_the_apps_keyboard_slots(
    tmp_path, monkeypatch
):
    np = pytest.importorskip("numpy")
    conv = _load("recording_to_dataset", "devtools/pc_control/recording_to_dataset.py")
    assert conv.keys_to_slot({"W", "A"}) == conv.CLASSES.index("move_forward_left")
    assert conv.keys_to_slot({"W"}) == conv.CLASSES.index("move_forward")
    assert conv.keys_to_slot(set()) == conv.CLASSES.index("no_keys")
    rec = _load("input_record", "devtools/pc_control/input_record.py")
    n = 12
    video = tmp_path / "play.mp4"
    video.write_bytes(b"x")
    video.with_suffix(".json").write_text(
        json.dumps({"fps": 10, "video_t_start": 100.0})
    )
    keys = np.zeros((n, len(rec.RECORDED_KEYS)), dtype=np.uint8)
    keys[:6, rec.RECORDED_KEYS.index("W")] = 1
    fg = np.array([1] * 9 + [0] * 3, dtype=np.uint8)  # last frames: game not in front
    mouse = np.zeros((n, 10), dtype=np.float32)
    mouse[:, 2] = -1.0  # dx signed: maps to 0.0
    np.savez_compressed(video.with_suffix(".inputs.npz"), t=100.0 + np.arange(n) / 10, mouse=mouse, keys=keys, fg=fg,
                        rect=np.zeros((n, 4), dtype=np.int32))  # fmt: skip
    video.with_suffix(".inputs.json").write_text(
        json.dumps({"keys": rec.RECORDED_KEYS, "mouse_labels": rec.MOUSE_LABELS})
    )
    monkeypatch.setattr(
        conv,
        "read_frames",
        lambda v, fps, size: np.zeros((n, 18, 32, 3), dtype=np.uint8),
    )
    from bot_mmorpg.config.key_maps import KeyMap

    out = conv.convert(
        video,
        "play-set",
        "testgame",
        tmp_path / "ds",
        (32, 18),
        keymap=KeyMap.for_space("extended"),
    )
    used = out["mmorpg_actions_used"]
    # the fake mouse moves left on every frame (dx = -1), so every frame in play is also a camera turn, never idle
    assert used["move_forward"] == 6 and used["camera_left"] == 9 and "idle" not in used
    assert out["frames"] == n and out["frames_in_play"] == 9
    from bot_mmorpg.plugins.ai_training.dataset import load_episode, load_manifest

    m = load_manifest(tmp_path / "ds", "play-set")
    frames, labels, mask = load_episode(tmp_path / "ds", "play-set", m["episodes"][0])
    assert m["episodes"][0]["provenance"] == "human_recorded"
    assert labels[0] == conv.CLASSES.index("move_forward") and labels[
        8
    ] == conv.CLASSES.index("no_keys")
    assert mask.tolist() == [True] * 9 + [False] * 3
    with np.load(
        tmp_path / "ds" / "play-set" / "episodes" / "play.mouse.npz", allow_pickle=False
    ) as z:
        assert z["mouse"].shape == (n, 10) and float(z["mouse"][0, 2]) == 0.0
    with np.load(
        tmp_path / "ds" / "play-set" / "episodes" / "play.actions.npz",
        allow_pickle=False,
    ) as z:
        assert z["actions"].shape == (n, 73)
    assert (
        m["mmorpg_actions"]["space"] == "extended"
        and len(m["mmorpg_actions"]["actions"]) == 73
    )


def test_mmorpg_key_map_labels_skills_targeting_camera_and_rebinds():
    from bot_mmorpg.config.key_maps import KeyMap

    km = KeyMap.for_space("extended")
    still = [0.5, 0.5, 0, 0, 0, 0, 0, 0, 0, 0]
    assert km.active({"W", "A"}, still) == [
        "move_forward_left"
    ]  # one direction, the longest combination
    assert set(km.active({"W", "1", "Tab"}, still)) == {
        "move_forward",
        "skill_1",
        "target_nearest",
    }
    assert km.active({"Shift", "1"}, still) == [
        "skill_shift_1"
    ]  # not skill_1 and sprint as well
    assert km.active(set(), still) == ["idle"]
    turn = [
        0.5,
        0.5,
        0.05,
        0,
        0,
        0,
        0,
        1,
        0,
        0.5,
    ]  # moving right with RMB held, scrolling up
    assert {"camera_right", "attack_heavy", "zoom_in"} <= set(km.active(set(), turn))
    # the same key on two actions: the first keeps it, the second is reported, not silently doubled
    assert ("swim_up", "Space", "jump") in km.ambiguous
    assert km.active({"Space"}, still) == ["jump"]
    rebound = KeyMap.for_space(
        "extended", {"skill_1": "Q", "use_item": None}, camera_button="RMB"
    )
    assert "skill_1" in rebound.active(
        {"Q"}, still
    ) and "use_item" not in rebound.active({"Q"}, still)
    no_rmb = [0.5, 0.5, 0.05, 0, 0, 0, 0, 0, 0, 0]
    assert "camera_right" not in rebound.active(
        set(), no_rmb
    )  # camera only while RMB is held
    assert len(km.encode({"W"}, still)) == 73
    with pytest.raises(ValueError):
        KeyMap.for_space("extended", {"not_an_action": "Q"})


def test_every_extended_key_is_recorded_and_the_example_key_map_loads():
    from bot_mmorpg.config.key_maps import KeyMap

    rec = _load("input_record", "devtools/pc_control/input_record.py")
    km = KeyMap.load(
        ROOT / "devtools" / "pc_control" / "keymaps" / "example_mmorpg.json"
    )
    recorded = {" ": "Space"}.get
    names = {recorded(k, k) for k in rec.RECORDED_KEYS}
    assert set(KeyMap.for_space("extended").keys_needed()) <= names
    assert km.camera_button == "RMB" and km.bindings["dodge"] == ("V",)


def test_veloren_key_map_follows_veloren_defaults_and_every_key_is_recorded():
    from bot_mmorpg.config.key_maps import KeyMap

    km = KeyMap.load(ROOT / "devtools" / "pc_control" / "keymaps" / "veloren.json")
    still = [0.5, 0.5, 0, 0, 0, 0, 0, 0, 0, 0]
    assert km.ambiguous == []
    assert km.active({"W", "Shift"}, still) == [
        "move_forward",
        "crouch",
    ]  # Shift is Sneak in Veloren
    assert km.active({"Q"}, still) == ["skill_0"]  # Slot10
    assert km.active(set(), [0.5, 0.5, 0, 0, 0, 0, 0, 0, 1, 0]) == [
        "dodge"
    ]  # Roll on the middle button
    assert km.active({"Tab"}, still) == [
        "weapon_swap"
    ]  # SwapLoadout, no tab-targeting in Veloren
    rec = _load("input_record", "devtools/pc_control/input_record.py")
    names = {{" ": "Space"}.get(k, k) for k in rec.RECORDED_KEYS}
    assert set(km.keys_needed()) <= names


def test_input_record_counts_any_window_of_the_game_program_as_in_front():
    import ctypes

    rec = _load("input_record", "devtools/pc_control/input_record.py")

    class U:
        def __init__(self, fg, owner):
            self.fg, self.owner = fg, owner

        def GetForegroundWindow(self):
            return self.fg

        def GetWindowThreadProcessId(self, hwnd, ref):
            ref._obj.value = self.owner

    assert rec.in_front(U(7, 0), ctypes, 7, 100)  # the game's own window
    assert rec.in_front(U(9, 100), ctypes, 7, 100)  # another window of the same program
    assert not rec.in_front(
        U(9, 555), ctypes, 7, 100
    )  # some other program: nothing recorded


def test_any_game_the_owner_names_but_never_private_apps_or_games_that_forbid_bots(
    monkeypatch,
):
    pol = control.load_policy()
    monkeypatch.setenv("BOTMMO_PC_CONTROL", "1")
    monkeypatch.delenv("BOTMMO_PC_GAMES", raising=False)
    with pytest.raises(control.ControlError, match="BOTMMO_PC_GAMES=hades.exe"):
        control.check("Hades.exe", "input", pol)
    monkeypatch.setenv("BOTMMO_PC_GAMES", "hades.exe, celeste.exe")
    assert control.check("Hades.exe", "input", pol)["scope"].startswith("owner")
    assert control.check("sc2_x64.exe", "capture", pol)
    monkeypatch.setenv("BOTMMO_PC_GAMES", "*")
    assert control.check("SomeNewGame.exe", "input", pol)
    for exe in ("chrome.exe", "Discord.exe", "explorer.exe", "claude.exe"):
        with pytest.raises(control.ControlError, match="private app"):
            control.check(exe, "capture", pol)
    with pytest.raises(control.ControlError, match="only the owner can allow it"):
        control.check(
            "GenshinImpact.exe", "input", pol
        )  # * never includes games whose rules forbid bots
    with pytest.raises(control.ControlError, match="never list"):
        control.check("r5apex.exe", "input", pol)
    assert control.allowed("SomeNewGame.exe", "input", pol, switch=False)
    monkeypatch.delenv("BOTMMO_PC_CONTROL")
    assert not control.allowed("SomeNewGame.exe", "input", pol)
    assert control.allowed("SomeNewGame.exe", "input", pol, switch=False)
    assert "BOTMMO_PC_CONTROL" not in __import__("os").environ


def test_keys_for_playing_but_never_alt_or_the_windows_key():
    assert control.vk_of("W") == ord("W") and control.vk_of("shift") == 0x10
    assert control.vk_of("f1") == 0x70 and control.vk_of("f12") == 0x7B
    for bad in ("alt", "Win", "lwin", "altgr"):
        with pytest.raises(control.ControlError, match="refused"):
            control.vk_of(bad)
    with pytest.raises(control.ControlError, match="unknown key"):
        control.vk_of("printscreen")
    assert control.MAX_HOLD == 10.0 and set(control.BUTTONS) == {
        "left",
        "right",
        "middle",
    }


def test_games_that_forbid_bots_only_when_the_owner_names_them_exactly(monkeypatch):
    """Owner, 2026-12-26: Genshin Impact / GTA V may be driven on the owner's own PC and account, at their own risk,
    when they name that exact game; * never includes them; competitive anti-cheat games stay untouched."""
    pol = control.load_policy()
    monkeypatch.setenv("BOTMMO_PC_CONTROL", "1")
    for exe in ("GenshinImpact.exe", "GTA5.exe", "HoYoPlay.exe"):
        assert exe.lower() in pol["_owner_only"] and exe.lower() not in pol["_never"]
        monkeypatch.setenv("BOTMMO_PC_GAMES", "*")
        with pytest.raises(control.ControlError, match="only the owner can allow it"):
            control.check(exe, "input", pol)
        monkeypatch.setenv("BOTMMO_PC_GAMES", f"{exe},other.exe")
        assert control.check(exe, "input", pol)["scope"].startswith("owner")
        assert control.check(exe, "capture", pol)
    monkeypatch.setenv("BOTMMO_PC_GAMES", "Gw2-64.exe")
    with pytest.raises(control.ControlError, match="never list"):
        control.check("Gw2-64.exe", "input", pol)


def test_route_walk_checks_the_route_and_varies_each_take():
    import random

    rw = _load("route_walk", "devtools/pc_control/route_walk.py")
    route = rw.load_route(ROOT / "devtools/pc_control/routes/example_walk.json")
    same = rw.varied(route["steps"], random.Random(1), 0)
    assert same == route["steps"]
    takes = [rw.varied(route["steps"], random.Random(k), 1.0) for k in range(20)]
    holds = {tuple(s["seconds"] for s in t if "hold" in s) for t in takes}
    assert len(holds) > 10  # every take is a little different
    assert all(
        s["seconds"] <= rw.control.MAX_HOLD for t in takes for s in t if "hold" in s
    )
    assert any(
        len(t) > len(route["steps"]) for t in takes
    )  # some takes start wrong and recover
    assert 10 < rw.length(route["steps"]) < 30


def test_route_walk_refuses_alt_and_the_windows_key(tmp_path):
    rw = _load("route_walk", "devtools/pc_control/route_walk.py")
    for bad in (
        {"hold": "alt+f4", "seconds": 1},
        {"key": "win"},
        {"hold": "w", "seconds": 60},
        {"jump": 1},
    ):
        p = tmp_path / "r.json"
        p.write_text(json.dumps({"steps": [bad]}))
        with pytest.raises((SystemExit, rw.control.ControlError)):
            rw.load_route(p)
