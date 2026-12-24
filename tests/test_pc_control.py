"""pc_control: AI coders may see and drive game windows only within policy (owner, 2026-12-24; docs/pc-control.md)."""

import importlib.util
import json
import sys
from pathlib import Path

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
