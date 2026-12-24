"""Veloren quest player: loopback only, a really new map per seed, routes, dialogue parsing, turned training scenes."""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import pytest

DIR = Path(__file__).resolve().parents[1] / "devtools" / "veloren"


def _load(name):
    sys.path.insert(0, str(DIR))
    spec = importlib.util.spec_from_file_location(name, DIR / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_server_settings_are_loopback_only_and_make_a_new_map(tmp_path):
    q = _load("quest_env")
    text = (DIR / "server_settings.ron").read_text(encoding="utf-8")
    t = q.loopback_settings(text, 1301, 14120, tmp_path)
    assert "0.0.0.0" not in t and "[::]" not in t and '"127.0.0.1:14120"' in t
    assert (
        "auth_server_address: None" in t
        and "Global(PvE)" in t
        and "world_seed: 1301" in t
    )
    assert (
        "map_file: Some(Save(" in t
    )  # without a map file every seed is the same built-in land
    (tmp_path / "world.map").write_bytes(b"x")
    assert "map_file: Some(Load(" in q.loopback_settings(text, 1301, 14120, tmp_path)


def test_questbot_refuses_any_server_that_is_not_this_pc():
    src = (DIR / "questbot" / "src" / "main.rs").read_text(encoding="utf-8")
    assert 'addr.starts_with("127.0.0.1:")' in src and "std::process::exit(2)" in src


def test_route_goes_around_a_cliff_and_ends_at_the_goal():
    p = _load("quest_player")
    alt = {
        (x, y): (200.0 if x == 5 and y != 9 else 100.0)
        for x in range(12)
        for y in range(12)
    }
    r = p.plan_route(alt, 0.0, (40.0, 40.0), (330.0, 40.0))
    assert r[-1] == (330.0, 40.0)
    assert any(int(x // 32) == 5 and int(y // 32) == 9 for x, y in r)  # through the gap


def test_game_texts_are_read():
    p = _load("quest_player")
    msg = 'Localized { key: "npc-response-quest-messenger-ask", args: {"coins": Nat(212), "name": Content(Plain("Leseph")), "site": Content(Plain("Oak"))} }'
    assert p.arg(msg, "coins") == "212" and p.arg(msg, "name") == "Leseph"
    assert (
        p.option(
            {"options": [[0, 'key: "common-yes"'], [1, 'key: "common-no"']]},
            "common-no",
        )
        == 1
    )
    assert (
        p.time_limit({"from": (0, 0), "target": (1000, 0)}) == 560
        and p.time_limit({"from": (0, 0), "target": (9, 0)}) == 300
    )


def test_turned_scenes_keep_label_goal_and_ground_together():
    torch = pytest.importorskip("torch")
    n, t = _load("quest_net"), _load("quest_train")
    h = torch.zeros(1, 25, 25)
    h[0, 12, 20] = 5  # a bump to the east (+x)
    s = torch.zeros(1, n.N_SCALAR)
    s[0, 0] = 1.0  # goal to the east
    d = torch.tensor([n.direction_class(1, 0)])
    for k in range(4):
        for m in (False, True):
            h2, _, s2, d2 = t.turn(h, h.clone(), s, d, k, m)
            y, x = [int(v) for v in (h2[0] == 5).nonzero()[0]]
            a = float(d2[0]) / n.N_DIR * 2 * math.pi
            assert (round(math.cos(a)), round(math.sin(a))) == (
                round(float(s2[0, 0])),
                round(float(s2[0, 1])),
            )
            assert ((x - 12) // 8, (y - 12) // 8) == (
                round(float(s2[0, 0])),
                round(float(s2[0, 1])),
            )


def test_character_lets_go_of_a_wall_only_when_the_way_leads_down():
    p = _load("quest_player")
    h = [0] * 625
    o = {"ground": False, "water": False, "state": "Climb(Data {", "h": h}
    assert not p.should_let_go(o, 1, 0)  # level ahead: climb on
    for x in (13, 14):
        h[12 * 25 + x] = -4
    assert p.should_let_go(o, 1, 0) and not p.should_let_go(o, -1, 0)
    assert not p.should_let_go({**o, "ground": True}, 1, 0)
    for x in (13, 14):
        h[12 * 25 + x] = -13
    assert not p.should_let_go(o, 1, 0)  # too deep: a fall like that hurts
