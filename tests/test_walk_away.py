"""Hit while fighting is off: walk away first (devtools/survival/leave.py)."""

import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[1] / "devtools" / "survival"))
import leave as lv  # noqa: E402

ALL = list(range(0, 360, 45))


def _go(health, walking=None, bars=(), free=ALL, hold=None, moves=True):
    """``health``: one value per look, the last one stays."""
    t, held, xs, n = [0.0], [], [], [0]
    pos = np.array([50.0, 50.0])

    def look():
        i, n[0] = n[0], n[0] + 1
        t[0] += 0.2
        ok = True if walking is None else walking[min(i, len(walking) - 1)]
        return {"health": health[min(i, len(health) - 1)], "walking": ok, "bars": list(bars), "pos": pos.copy()}  # fmt: skip

    def walk(way):
        if way is None:
            return {"ok": True}
        if not held or held[-1] != way:
            held.append(way)
        a = np.radians(way)
        pos[:] += np.array([np.sin(a), -np.cos(a)]) * 0.6 * moves
        return hold(way) if hold else {"ok": True}

    trail = [
        np.array([50.0 - k, 50.0]) for k in range(40, -1, -1)
    ]  # it came from the west
    r = lv.leave(look, walk, lambda: xs.append(1), lambda: t[0], lambda s: t.__setitem__(0, t[0] + s), pos, trail,
                 lambda blocked: [w for w in free if w not in blocked])  # fmt: skip
    return r, held, xs


def test_an_enemy_out_of_sight_means_back_along_the_own_trail():
    r, held, _ = _go([0.8])
    assert r["away"] and held == [270]  # one way, no turning


def test_away_from_every_bar_in_sight_even_when_the_trail_leads_there():
    r, held, _ = _go([0.8], bars=[270, 300])
    assert all(lv.apart(w, b) >= 90 for w in held for b in (270, 300))
    assert not r["away"] and "in sight" in r["why"]
    assert r["seconds"] < lv.LONGEST_S + 2


def test_it_keeps_going_while_it_is_still_losing_health():
    short = _go([0.8])[0]
    r = _go([0.9 - 0.05 * (i // 5) for i in range(50)])[0]
    assert r["away"] and r["seconds"] > short["seconds"]
    r = _go([0.9] * 40 + [0.8])[0]  # hit again while it stands and watches
    assert r["away"] and r["seconds"] > short["seconds"] + 1


def test_unreadable_health_a_new_character_and_a_lost_screen_end_it():
    r, held, _ = _go([0.8, None])  # 2026-12-27, live: it let go here and was hit on
    assert not r["away"] and "cannot be read" in r["why"]
    assert held and r["seconds"] >= lv.LONGEST_S
    r, held, xs = _go([None], walking=[False])  # a menu: nothing is pressed
    assert "are gone" in r["why"] and held == [] and xs == []
    assert _go([0.8, None, 0.8])[0]["away"]  # one flash is nothing
    assert "another character" in _go([0.3, 0.9])[0]["why"]
    r, held, xs = _go([0.8], walking=[False])
    assert "screen is gone" in r["why"] and held == [] and len(xs) == 1
    r, _, xs = _go([0.8], walking=[True, False, True])
    assert r["away"] and len(xs) == 1  # ran up a rock, let go, went on


def test_water_walls_and_no_way_out():
    _, held, _ = _go([0.8], free=[w for w in ALL if w != 270])  # water that way
    assert 270 not in held
    _, held, _ = _go([0.8], moves=False)
    assert len(set(held)) == len(held)  # it did not move: never the same way twice
    assert "no free way" in _go([0.8], free=[])[0]["why"]
    assert "refused" in _go([0.8], hold=lambda w: {"ok": False, "error": "x"})[0]["why"]


def test_it_does_not_wait_for_the_level_while_it_is_being_hit():
    import leave

    for hits, longest in ((True, 0.7), (False, leave.READ_S + 0.3)):
        t = [0.0]

        def look(hits=hits, t=t):
            hp = 0.9 - (0.1 * t[0] if hits else 0.0)
            return {"health": hp, "walking": True, "bars": [0.0], "pos": None}

        leave.face(look, lambda *a, **k: {"ok": True}, lambda t=t: t[0], lambda s, t=t: t.__setitem__(0, t[0] + s), lambda: 0.0, lambda: None)  # fmt: skip
        assert t[0] <= longest and (hits or t[0] >= leave.READ_S - 0.3)


def test_low_health_ends_the_running_at_once_when_asked_to():
    """Pretend hours, 2026-12-28: below half health a teleport is better than running on."""
    now = [0.0]

    def look():
        now[0] += 0.1
        return {"health": 0.8 - 0.2 * (now[0] > 1) - 0.2 * (now[0] > 2), "walking": True, "bars": [0], "pos": (now[0], 0)}  # fmt: skip

    r = lv.leave(look, lambda way: {"ok": True}, lambda: None, lambda: now[0], lambda s: None, (0, 0), [], lambda b: [180], low=0.5)  # fmt: skip
    assert not r["away"] and r["why"] == "health is low" and r["seconds"] < 3
