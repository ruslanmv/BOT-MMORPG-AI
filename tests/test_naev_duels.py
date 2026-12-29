"""Naev duels: fair, repeatable starts and an honest score. The game itself is not needed."""

import importlib.util
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "devtools" / "naev"


def _load(name):
    """Load it for this test only: other tests have files called train.py and arena.py too."""
    before = {n: sys.modules.pop(n) for n in ("arena", "train") if n in sys.modules}
    path = list(sys.path)
    sys.path.insert(0, str(DIR))
    try:
        spec = importlib.util.spec_from_file_location(name, DIR / f"{name}.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.path[:] = path  # train.py adds its folder as well
        for n in ("arena", "train"):
            sys.modules.pop(n, None)
        sys.modules.update(before)


def test_a_seed_always_gives_the_same_duel_and_sides_change():
    arena, train = _load("arena"), _load("train")
    assert arena.duel(5, "x", "y") == arena.duel(5, "x", "y") != arena.duel(6, "x", "y")
    assert train.sided(7, "enemy")["a"] == "duelist" == train.sided(8, "enemy")["b"]


def test_a_double_knock_out_is_not_a_win():
    train = _load("train")
    r = {"seed": 7, "a_won": False, "b_won": False, "a_left": 0, "b_left": 0, "a_hp": 0, "b_hp": 0}  # fmt: skip
    won = {**r, "a_won": True, "a_left": 1, "a_hp": 50}
    assert train.score(r) < 0.5 < 1 <= train.score(won)
    assert (
        train.score({**won, "seed": 8}) == 0
    )  # the same result seen from the other side


def test_both_ships_get_the_same_parts_and_lose_their_factions_own():
    arena, start = _load("arena"), (DIR / "duel_start.lua").read_text(encoding="utf-8")
    assert 'rmOutfit("cores")' in start and "cargoRm" in start
    assert arena.lua({"a": [1, True, "x"]}) == '{a = {1, true, "x"}}'
    assert len(arena.CORES) == 3
