"""Explore engine: the self-built map (recognise, dead end and back, lookalike destination, blocked way), no game."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_simulate as simulate  # noqa: E402
from maze_memory import Memory  # noqa: E402

E, W, N, S = 0, 1, 2, 3
LOOK = np.eye(8)


def test_dead_end_then_back_to_the_crossing_and_another_way():
    m = Memory()
    crossing = m.arrive(LOOK[0], [E, N, S], (0, 0))
    first, why = m.decide()
    assert why == "new way"
    m.leave(first)
    dx, dy = ((1, 0), (-1, 0), (0, 1), (0, -1))[first]
    back = (1, 0, 3, 2)[first]
    m.arrive(LOOK[1], [back], (dx, dy))
    assert m.log[-1]["why"] == "dead end"
    way, why = m.decide()
    assert way == back and why == "going back to an untried way"
    m.leave(way)
    assert (
        m.arrive(LOOK[0], [E, N, S], (-dx * 1.1, -dy * 0.9)) == crossing
    )  # recognised, although it drifted
    assert np.allclose(m.pos, 0)  # and the drift is gone
    second, _ = m.decide()
    assert second != first  # it remembers where the first way led


def test_lookalike_places_stay_apart_and_a_wrong_destination_is_ruled_out():
    m = Memory()
    m.arrive(LOOK[0], [E], (0, 0))
    m.leave(E)
    far = m.arrive(
        LOOK[0], [W, E], (1, 0)
    )  # looks the same, but it moved: another place
    assert far == 1
    m.set_goal(LOOK[0])
    m.not_it.add(0)
    way, why = m.decide()  # standing on a lookalike and the run goes on
    assert far in m.not_it and way == E and why == "new way"


def test_a_blocked_way_is_remembered_and_the_route_changes():
    m = Memory()
    m.arrive(LOOK[0], [E, N], (0, 0))
    for look, ways, d, moved in (
        (1, [W, N], E, (1, 0)),
        (2, [S, W], N, (0, 1)),
        (3, [E, S], W, (-1, 0)),
        (0, [E, N], S, (0, -1)),
    ):
        m.leave(d)
        m.arrive(LOOK[look], ways, moved)
    assert (
        len(m.places) == 4 and m.at == 0
    )  # once round the block, back at the start: a loop, not a fifth place
    m.set_goal(LOOK[1])
    assert m.decide()[0] == E
    m.leave(E)
    m.blocked()
    way, why = m.decide()
    assert way == N and why == "to the destination" and m.route == [0, 3, 2, 1]


def test_memory_beats_the_same_senses_without_memory_and_final_seeds_are_refused():
    seeds = range(31001, 31041)
    for block in (False, True):
        r = {
            k: [
                x for x in (simulate.run(s, k, block) for s in seeds) if "skip" not in x
            ]
            for k in (True, False)
        }
        got = {k: sum(x["reached"] for x in v) for k, v in r.items()}
        assert got[True] >= 0.9 * len(r[True]) and got[True] > got[False]
    with pytest.raises(SystemExit):
        simulate.run(37001, True)


def test_it_never_gives_up_a_missed_way_is_found_by_looking_again():
    m = Memory()
    m.arrive(LOOK[0], [E], (0, 0))  # its eyes missed the way north
    m.leave(E)
    m.arrive(LOOK[1], [W], (1, 0))
    way, why = m.decide()
    assert way == W and why == "looking again for a missed way"
    m.leave(way)
    m.arrive(LOOK[0], [E, N], (-1, 0))  # now it sees it
    assert m.decide() == (N, "new way")


def test_a_way_shut_by_one_wrong_look_is_tried_again_and_opens():
    m = Memory()
    m.arrive(LOOK[0], [E], (0, 0))
    m.leave(m.decide()[0])
    m.blocked()
    way, why = m.decide()
    assert way == E and why == "trying a shut way again"
    m.leave(way)
    m.arrive(LOOK[1], [W], (1, 0))
    assert not m.places[0].closed and not m.places[1].closed


def test_nothing_looks_open_at_the_start_so_it_tries_every_side():
    m, tried = Memory(), set()
    m.arrive(LOOK[0], [], (0, 0))
    for _ in range(4):
        way, why = m.decide()
        assert why == "trying a side that never looked open"
        tried.add(way)
        m.leave(way)
        m.blocked()
    assert tried == {E, W, N, S} and m.decide()[0] is not None


def test_one_glance_confirms_only_the_place_the_map_expects():
    import numpy as np
    from maze_memory import STEP, Memory

    rng = np.random.default_rng(3)
    a, b = rng.normal(size=32), rng.normal(size=32)  # four views of eight numbers each
    m = Memory(alike=0.7)
    m.arrive(a, [0], (0, 0))
    m.leave(0)
    assert m.expected() is None and not m.confirm(
        b[:8]
    )  # never been there: look around
    m.arrive(b, [0, 1], STEP[0])
    m.leave(1)
    assert m.expected() == 0
    assert (
        not m.confirm(-a[8:16]) and m.came is not None
    )  # another view: look around first
    assert m.confirm(a[8:16]) and m.at == 0 and m.came is None
    snap = m.snapshot(1.0, 0, "new way")
    assert snap["at"] == 0 and len(snap["places"]) == 2 and not snap["told"]


def test_after_an_unnoticed_wrong_move_it_finds_itself_again():
    """It believes it walked one corridor but walked two; at a place it knows well it notices and drops the false part."""
    import numpy as np
    from maze_memory import STEP, Memory

    rng = np.random.default_rng(5)
    looks = rng.normal(size=(6, 32))
    m = Memory(alike=0.7)
    m.arrive(looks[0], [0], (0, 0))
    for i in range(1, 5):
        m.leave(0)
        m.arrive(looks[i], [0, 1], STEP[0])
    for i in (3, 2):
        m.leave(1)
        m.arrive(looks[i], [0, 1], STEP[1])
    assert m.found_again == 0 and len(m.places) == 5
    m.leave(1)
    m.arrive(
        looks[5], [0, 1], STEP[1]
    )  # a place it cannot match: drawn new, at the wrong spot
    assert len(m.places) == 6
    m.leave(1)
    m.arrive(looks[4], [0, 1], STEP[1])  # really the far end: one match is only a hint
    assert m.found_again == 0 and len(m.places) == 7
    m.leave(1)
    at = m.arrive(looks[3], [0, 1], STEP[1])  # the second one agrees
    assert at == 3 and m.found_again == 1 and len(m.places) == 5
    assert list(m.pos) == [3, 0]
    assert all(j is None or j < 5 for p in m.places for j in p.ways.values())


def test_a_wall_seen_at_a_known_place_shuts_that_way_and_keeps_the_place():
    import numpy as np
    from maze_memory import STEP, Memory

    rng = np.random.default_rng(8)
    a, b, c = rng.normal(size=(3, 64))
    wall = rng.normal(size=16)
    m = Memory(alike=0.7)
    m.arrive(a, [0, 2], (0, 0))
    m.leave(0)
    m.arrive(b, [1], STEP[0])
    m.leave(1)
    m.arrive(a, [0, 2], STEP[1])
    m.leave(2)
    m.arrive(c, [2, 3], STEP[2])
    m.leave(3)
    changed = a.copy()
    changed[:16] = 1.5 * wall  # looking east there is a wall now
    assert m.arrive(changed, [2], STEP[3]) == 0
    assert len(m.places) == 3 and m.seen_shut == 1
    assert 0 in m.places[0].closed and 1 in m.places[1].closed
    assert m.decide()[0] == 2  # north again, not into the wall


def test_with_the_known_way_shut_it_tries_the_new_way_towards_the_destination():
    import numpy as np
    from maze_memory import STEP, Memory

    looks = np.random.default_rng(9).normal(size=(4, 64))
    m = Memory(alike=0.7, goal_alike=0.7)
    m.arrive(
        looks[0], [1, 0], (0, 0)
    )  # never tried: west of place 0, away from the destination
    for i, ways in (
        (1, [1, 0]),
        (2, [1, 0, 2]),
        (3, [1]),
    ):  # never tried: north of place 2
        m.leave(0)
        m.arrive(looks[i], ways, STEP[0])
    m.set_goal(looks[3][:16])
    for _ in range(2):
        m.leave(1)
        m.arrive(looks[m.expected()], [1, 0], STEP[1])
    m.places[2].closed.add(0)
    m.places[3].closed.add(1)
    assert m.at == 1 and m.goal_place() == 3
    assert (
        m.decide()[0] == 0
    )  # both new ways are two corridors away; this one leads towards it


def test_a_lookalike_fools_it_only_once():
    import numpy as np
    from maze_memory import Memory

    look = np.eye(64)
    m = Memory(alike=0.7)
    for i in range(
        8
    ):  # a straight line of places; 1, 2 and 5, 6 will be mixed up with places elsewhere
        m.arrive(look[i], [0, 1], (0 if i == 0 else 1, 0))
        m.leave(0)
    m.sure = len(m.places)

    def jump(a, b):
        """Two agreeing looks at the wrong spot: it believes it is at place b."""
        m.pos = m.places[a].pos + (0.0, 9.0) - (1.0, 0.0)
        m.came, m.hints = None, []
        m.arrive(look[a], [0, 1], (1, 0))
        m.came = None
        m.arrive(look[b], [0, 1], (1, 0))
        return m.found_again

    assert jump(1, 2) == 1 and m.at == 2
    assert (
        jump(5, 6) == 2 and m.at == 6
    )  # it corrects itself: the first time was a lookalike
    assert m.fooled == {2}
    assert jump(1, 2) == 2  # the same lookalike again: not believed
