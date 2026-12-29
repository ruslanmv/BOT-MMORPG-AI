"""Farming in the walking explorer: a round to things she met before. Made-up land only, no game."""

import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "devtools" / "outdoor_map")]
import detect  # noqa: E402
import farm_round as fr  # noqa: E402
import modes  # noqa: E402
import prompts as pr  # noqa: E402

TRAIL = [np.array([float(x), 0.0]) for x in range(0, 101, 5)]  # she walked east


def finds(tmp_path, *xs):
    f = pr.Finds(tmp_path / "m.finds.jsonl")
    for x in xs:
        f.note("item", (x, 1.0))
    return f


def walk(r, pos, t=0.0, until=200.0, take=lambda pos: False):
    pos, ways = np.array(pos, float), []
    while t < until and (p := r.target(t, pos)) is not None:
        d = p - pos
        pos = pos + d / max(np.hypot(*d), 1e-6) * min(np.hypot(*d), 1.0)
        ways.append(pos.copy())
        t += 0.5
        if take(pos):
            r.took(t, pos)
    return t, pos, ways


def test_a_round_visits_the_known_things_and_what_is_gone_is_left(tmp_path):
    r = fr.Round(finds(tmp_path, 20, 50, 80))
    assert r.on(0.0, (0, 0), TRAIL, [0], True, 600)
    there = [20.0, 80.0]

    def take(pos):
        for x in there:
            if np.hypot(pos[0] - x, pos[1] - 1) < 2:
                there.remove(x)
                return True
        return False

    t, _, ways = walk(r, (0, 0), take=take)
    assert not there and r.count["taken"] == 2 and r.count["not_there"] == 1
    assert not r.active and max(abs(p[1]) for p in ways) < 3  # on her own trail
    assert not r.on(t + 1, (80, 0), TRAIL, [0], True, 600)  # not again at once


def test_too_few_things_or_danger_mean_no_round(tmp_path):
    r = fr.Round(finds(tmp_path, 20, 50))
    assert not r.on(0.0, (0, 0), TRAIL, [0], True, 600)
    assert "only 2 things" in r.count["why_not"]
    r = fr.Round(finds(tmp_path, 20, 50, 80))
    assert not r.on(0.0, (0, 0), TRAIL, [0], False, 600)  # somebody is near
    assert r.on(0.5, (0, 0), TRAIL, [0], True, 600)
    r.target(0.5, np.zeros(2))
    for t in range(1, 40):  # held up for 40 s: nothing is given up
        assert not r.on(float(t), (0, 0), TRAIL, [0], False, 600)
    assert r.on(40.0, (0, 0), TRAIL, [0], True, 600)
    assert r.target(40.0, np.zeros(2)) is not None and not r.count["not_reached"]


def test_a_place_where_she_fell_is_never_part_of_a_round(tmp_path):
    f = finds(tmp_path, 50, 70, 90)
    for bump, ok in ((True, True), (False, False)):
        walls = detect.Blocked()
        walls.add((30.0, 0.0), 90, bump=bump)  # going east from here
        r = fr.Round(f, walls=walls)
        assert r.on(0.0, (0, 0), TRAIL, [0], True, 600) is ok


def test_old_maps_say_nothing_about_bumps_so_all_their_walls_are_dangers(tmp_path):
    import json

    import memory

    old, new = tmp_path / "old.json", tmp_path / "new.json"
    old.write_text(json.dumps({"visited": [], "walls": [[[0, 0], 90]]}))
    assert memory.load_bumps(old) == set()
    walls = detect.Blocked()
    walls.add((0, 0), 90)
    walls.add((5, 0), 45, bump=True)
    memory.save_state(new, [], walls.walls, bumps=walls.bumps)
    assert memory.load_bumps(new) == {1}
    assert walls.danger((0, 0), 90) and not walls.danger((9.5, 0), 0)
    assert walls.blocked((9.5, 0), 0)


def test_wishes_need_named_places(tmp_path, monkeypatch):
    import finder

    def item(n):
        return {
            "name": n,
            "kind": "Ore",
            "back_after_h": 72,
            "ways": ["mine"],
            "from": [],
        }

    monkeypatch.setattr(
        finder, "items", lambda: {n: item(n) for n in ("Cor Lapis", "Mint")}
    )

    places = finder.Places(tmp_path / ".dev-data" / "loot")
    for x in (20, 50, 80):
        places.note("Cor Lapis", "m", (x, 1))
    places.note("Mint", "m", (30, 1))
    r = fr.Round(finds(tmp_path, 10, 40, 60), places, "m", ["cor lapis"])
    assert {s["item"] for s in r.spots()} == {"Cor Lapis"} and len(r.spots()) == 3
    places.note("Cor Lapis", "m", (20, 1), taken=True)
    assert len(r.spots()) == 2  # taken a moment ago
    r.wall = lambda: time.time() + 80 * 3600
    assert len(r.spots()) == 3  # grown back

    def no_list():
        raise FileNotFoundError("the item list is not on this computer yet")

    monkeypatch.setattr(finder, "items", no_list)
    assert not r.on(0.0, (0, 0), TRAIL, [0], True, 600)
    assert "item list" in r.count["why_not"]


def test_the_farming_mode_keeps_what_the_user_typed():
    import types

    a = types.SimpleNamespace(farm="Mint")
    modes.apply(a, "farming")
    assert a.farm == "Mint"
    b = types.SimpleNamespace(farm=None)
    modes.apply(b, "farming")
    assert b.farm == ""
    c = types.SimpleNamespace(farm=None)
    modes.apply(c, "exploration")
    assert c.farm is None


def test_three_bumps_at_one_place_mean_caught_in_a_corner():
    import memory

    c = memory.Corner()
    c.hit(0.0, (0, 0))
    c.hit(2.0, (1, 0))
    assert not c.caught(2.0, (0, 0))
    c.hit(4.0, (0, 1))
    assert c.caught(4.0, (0, 0))
    assert not c.caught(4.0, (30, 0))  # she got away
    assert not c.caught(23.0, (0, 0))  # long ago
