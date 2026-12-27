"""Get unstuck: it notices a wall, only uses keys the AI learned, and gives up politely."""

from pathlib import Path

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay.unstuck import STUCK_S, TRIES, Unstuck

ROOT = Path(__file__).resolve().parents[1]
RNG = np.random.default_rng(0)
WORLD = RNG.integers(0, 255, (90, 4000, 3), np.uint8)


def view(x):
    return WORLD[:, x : x + 160]


def run(u, seconds, moving, holding=("W",), t0=0.0, x0=0, hero=False):
    """Ten pictures a second; every way out it asks for, with its time."""
    out = []
    for i in range(int(seconds * 10)):
        img = view(x0 + (i * 2 if moving else 0)).copy()
        if hero:  # the hero keeps running on the spot in the middle
            img[30:75, 60:100] = RNG.integers(0, 255, (45, 40, 3), np.uint8)
        got = u.step(img, set(holding), t0 + i / 10)
        if got is not None:
            out.append((round(i / 10, 1), got))
    return out


def test_walking_is_never_called_stuck():
    u = Unstuck({"W", "A", "S", "D"})
    assert run(u, 60, moving=True) == [] and u.times == 0


@pytest.mark.parametrize("hero", [False, True])
def test_a_wall_is_noticed_and_it_backs_up_first(hero):
    u = Unstuck({"W", "A", "S", "D", "Space"})
    run(u, 10, moving=True)
    got = run(u, 8, moving=False, t0=10, x0=200, hero=hero)
    assert STUCK_S <= got[0][0] <= STUCK_S + 1.5 and got[0][1] == {"S"}
    assert u.times == 1 and any(k & {"A", "D"} for _, k in got)


def test_standing_still_on_purpose_is_fine():
    u = Unstuck({"W", "A", "S", "D"})
    assert run(u, 20, moving=False, holding=()) == []
    assert run(u, 20, moving=False, holding=("1",), t0=20) == []  # fighting on the spot


def test_only_learned_keys_are_used():
    assert {k for _, ks in run(Unstuck({"W", "A"}), 60, False) for k in ks} <= {"W", "A"}  # fmt: skip
    assert run(Unstuck({"W"}), 30, False) == []  # no way back or aside: nothing to try


def test_it_gives_up_and_a_person_or_a_walk_resets_it():
    u = Unstuck({"W", "A", "S", "D"})
    run(u, 90, moving=False)
    assert u.gave_up and u.tries == TRIES and u.times == 1
    assert run(u, 20, moving=False, t0=90) == []
    u.person_helped()
    assert run(u, 8, moving=False, t0=110) and u.times == 2


def test_the_player_switches_it_on():
    js = (ROOT / "tauri-ui" / "js" / "teachplay.js").read_text(encoding="utf-8")
    assert "Get unstuck" in js and "unstuck: !!st.unstuck" in js
    from bot_mmorpg.plugins.gameplay import api

    src = Path(api.__file__).read_text(encoding="utf-8")
    assert "unstuck: bool = False" in src and "body.unstuck" in src
