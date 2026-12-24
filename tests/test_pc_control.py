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
    for exe in ("GenshinImpact.exe", "Gw2-64.exe", "GTA5.exe"):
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
            assert "not a listed game window" in str(e)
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
    for name in ("pc_windows", "pc_screenshot", "pc_click", "pc_key", "pc_move_window"):
        assert name in srv.TOOLS


def test_input_record_writes_the_base_mouse_vector_only_while_the_game_is_in_front(
    tmp_path, monkeypatch
):
    np = pytest.importorskip("numpy")
    rec = _load("input_record", "devtools/pc_control/input_record.py")
    assert len(rec.vk_codes()) == len(rec.KEY_LIST) == 43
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
    assert d["mouse"].shape[1] == 10 and d["keys"].shape[1] == 43
    front, back = d["fg"] == 1, d["fg"] == 0
    assert front.any() and back.any() and meta["frames_in_front"] == int(front.sum())
    assert (d["mouse"][back] == 0).all() and (
        d["keys"][back] == 0
    ).all()  # nothing from other windows
    assert (d["keys"][front][:, rec.KEY_LIST.index("W")] == 1).all()


def test_input_record_refuses_never_list_games():
    rec = _load("input_record", "devtools/pc_control/input_record.py")
    with pytest.raises(rec.control.ControlError):
        rec.record("GenshinImpact.exe", 1, Path("x.npz"))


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
    keys = np.zeros((n, len(rec.KEY_LIST)), dtype=np.uint8)
    keys[:6, rec.KEY_LIST.index("W")] = 1
    fg = np.array([1] * 9 + [0] * 3, dtype=np.uint8)  # last frames: game not in front
    mouse = np.zeros((n, 10), dtype=np.float32)
    mouse[:, 2] = -1.0  # dx signed: maps to 0.0
    np.savez_compressed(video.with_suffix(".inputs.npz"), t=100.0 + np.arange(n) / 10, mouse=mouse, keys=keys, fg=fg,
                        rect=np.zeros((n, 4), dtype=np.int32))  # fmt: skip
    video.with_suffix(".inputs.json").write_text(
        json.dumps({"keys": rec.KEY_LIST, "mouse_labels": rec.MOUSE_LABELS})
    )
    monkeypatch.setattr(
        conv,
        "read_frames",
        lambda v, fps, size: np.zeros((n, 18, 32, 3), dtype=np.uint8),
    )
    out = conv.convert(video, "play-set", "testgame", tmp_path / "ds", (32, 18))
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
