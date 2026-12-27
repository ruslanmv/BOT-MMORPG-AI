"""The explorer in the app: the tested version only, safe to load, and it lets go when the player leaves the game."""

import json
import re
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src/bot_mmorpg/plugins/explorer"


def test_the_app_and_the_final_test_use_the_same_version():
    """Every copied file names the tested commit; the full comparison is devtools/explore/to_app.py --check."""
    tool = (ROOT / "devtools/explore/to_app.py").read_text(encoding="utf-8")
    commit = re.search(r'^COMMIT = "(\w+)"', tool, re.M)[1]
    for name in ("maze", "memory", "hand", "eyes", "legs", "engine", "maze_mod"):
        head = (APP / f"{name}.py").read_text(encoding="utf-8")[:400]
        assert commit in head and "Do not edit" in head, name


def test_the_apps_memory_finds_its_way_in_a_maze():
    """The app's copy explores a maze on paper and walks to the destination, with perfect eyes and legs."""
    from bot_mmorpg.plugins.explorer.maze import STEP, Maze
    from bot_mmorpg.plugins.explorer.memory import Memory

    maze, rnd = Maze(100_001), np.random.default_rng(1)
    look = {c: rnd.normal(size=4 * 64) for c in maze.cells()}
    mem, at, moved = Memory(alike=0.7, goal_alike=0.75), maze.start, (0, 0)
    for turn in range(300):
        ways = [d for d, s in enumerate(STEP) if (at[0] + s[0], at[1] + s[1]) in maze.open(at)]  # fmt: skip
        if turn == 120:
            mem.set_goal(look[maze.goal][:64])
        if turn > 120 and at == maze.goal:
            break
        mem.arrive(look[at], ways, moved)
        way, _why = mem.decide()
        assert way in ways
        mem.leave(way)
        moved = STEP[way]
        at = (at[0] + moved[0], at[1] + moved[1])
    assert at == maze.goal and len(mem.places) <= len(maze.cells())


def test_the_two_networks_load_from_one_safe_file(tmp_path):
    torch = pytest.importorskip("torch")
    from bot_mmorpg.plugins.ai_training import export
    from bot_mmorpg.plugins.explorer.model import ARCHITECTURE, build_model

    net = build_model().eval()
    torch.save({"model_state_dict": net.state_dict()}, tmp_path / "model.pth")
    man = {"architecture": ARCHITECTURE, "weights_file": "model.pth", "weights_sha256": export._sha256(tmp_path / "model.pth")}  # fmt: skip
    (tmp_path / "student_manifest.json").write_text(json.dumps(man))
    again, _ = export.load_bundle(tmp_path)
    x = torch.zeros(1, 3, 90, 160)
    assert torch.allclose(net.eyes(x)[0], again.eyes(x)[0])
    assert again.legs(x, torch.zeros(1)).shape == (1, 4)


def test_it_lets_go_of_every_key_when_another_window_is_in_front():
    from bot_mmorpg.plugins.explorer.luanti import LeftTheGame, MazeGame

    class Window:
        front, sent = True, []

        def in_front(self):
            return self.front

        def key(self, name, down):
            self.sent.append((name, down))

    class Running:
        def poll(self):
            return None

    g = MazeGame.__new__(MazeGame)
    g.live, g.held, g.window, g.proc = True, set(), Window(), Running()
    g.key_down("w")
    g.window.front = False
    with pytest.raises(LeftTheGame):
        g.key_down("d")
    g.release_all()
    assert g.window.sent == [("w", True), ("w", False)] and not g.held and not g.live


def test_play_offers_it_only_where_it_was_tested(monkeypatch):
    from bot_mmorpg.plugins.explorer import luanti
    from bot_mmorpg.plugins.gameplay import packages
    from bot_mmorpg.plugins.gameplay.adapter import ALLOWED_OFFLINE_GAMES

    assert "luanti-maze" in ALLOWED_OFFLINE_GAMES and "luanti-maze" in packages.PLAYERS
    monkeypatch.delenv("BOTMMO_EXPLORER_WINDOWS", raising=False)
    monkeypatch.setattr(luanti.sys, "platform", "win32")
    ok, why = luanti.ready()
    assert not ok and "Linux" in why


def test_the_screen_shows_the_map_while_it_plays(tmp_path):
    """/play/status carries ``live`` only while a game runs, and a broken picture never disturbs it."""
    from bot_mmorpg.plugins.gameplay.play import PlayManager, _Run

    class Shows:
        def live(self):
            return {"text": "This way is new", "map": None}

    m = PlayManager(tmp_path)
    m._run = _Run("store:x", 1, state="running", adapter=Shows())
    assert m.status()["live"]["text"] == "This way is new"
    m._run.state = "finished"
    assert "live" not in m.status()
    js = (ROOT / "tauri-ui/js/modelstore.js").read_text(encoding="utf-8")
    assert "function liveMap()" in js and "st.playStatus.live" in js
