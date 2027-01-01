"""The pass rule of the Speed Dreams driver, without the game."""

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "devtools" / "speed_dreams"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def final():
    kept = {n: sys.modules.pop(n, None) for n in ("sd", "tracks")}
    path = list(sys.path)
    try:
        return load("speed_dreams_final", "final.py")
    finally:
        sys.path[:] = path
        for n, m in kept.items():
            sys.modules.pop(n, None)
            if m is not None:
                sys.modules[n] = m


GAME = {"simplix_sc": 100.0, "dandroid_sc": 110.0, "shadow_sc": 120.0}


def table(game_wins, new_wins, before=115.0):
    def row(name, won):
        return {
            "track": name,
            "ours": 105.0 if won else 111.0,
            "before": before,
            "game": GAME,
        }

    rows = [row(f"circuit/t{i}", i < game_wins) for i in range(6)]
    return rows + [row(f"road/gen-{9501 + i}", i < new_wins) for i in range(20)]


def test_the_rule_is_the_one_on_the_task_page():
    f = final()
    assert f.verdict(table(4, 14))["passed"]
    assert not f.verdict(table(3, 20))["passed"]
    assert not f.verdict(table(6, 13))["passed"]
    assert not f.verdict(table(6, 20, before=100.0))["passed"]
    rows = table(6, 20)
    rows[7]["ours"] = None
    assert not f.verdict(rows)["passed"]
    assert not f.verdict(table(6, 20)[:-1])["passed"]


def test_final_tracks_are_never_practice_and_never_known_from_torcs():
    f = final()
    parts = f.tracks.split()
    assert len(parts["final"]) == 6
    assert not set(parts["final"]) & set(parts["practice"] + parts["check"])
    assert not {t.split("/")[1] for t in parts["final"]} & f.tracks.IN_TORCS
