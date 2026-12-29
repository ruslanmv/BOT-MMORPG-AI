"""Explore engine step 1: the seeded maze layout has what the test needs: crossings, dead ends, loops, a reroute."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _mod():
    spec = importlib.util.spec_from_file_location(
        "explore_maze", ROOT / "devtools/explore/maze.py"
    )
    m = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


def test_every_maze_is_connected_with_crossings_dead_ends_and_loops():
    m = _mod()
    for seed in range(31001, 31013):
        z = m.Maze(seed)
        assert len(z._dist(z.start)) == z.cols * z.rows  # every place can be reached
        assert (
            z.crossings and z.dead_ends and len(z.links) > z.cols * z.rows - 1
        )  # a tree plus loops
        way = z.path(z.start, z.goal)
        assert way[0] == z.start and way[-1] == z.goal and len(way) >= 5
        assert z.links == m.Maze(seed).links  # the same seed is the same maze


def test_a_blocked_corridor_leaves_another_way_and_blocks_are_consistent():
    m = _mod()
    found = 0
    for seed in range(31001, 31021):
        z = m.Maze(seed)
        e = z.reroute_edge()
        if e is None:
            continue
        found += 1
        assert z.path(z.start, z.goal, {e}) and e in z.links
        walls = {(x, k) for x, k, _t in z.blocks()}
        assert not walls & set(z.edge_blocks(e))  # open before it is blocked
        assert all(t in m.TEXTURES for _x, _z, t in z.blocks())
        cx, cz = z.centre(z.start)
        assert (round(cx), round(cz)) not in walls  # the start is inside a corridor
    assert found >= 10  # enough mazes with a real detour for the rerouting test


def test_the_wall_closes_a_known_corridor_and_leaves_another_way():
    from maze import Maze, edge

    found = 0
    for seed in range(39001, 39031):
        m = Maze(seed)
        walked = set(m.links)
        for here in m.cells():
            e = m.edge_to_block(here, walked)
            if e is None:
                continue
            found += 1
            way = m.path(here, m.goal)
            steps = [edge(a, b) for a, b in zip(way, way[1:])]
            assert e in steps[1:] and len(steps) >= 4 and m.path(here, m.goal, {e})
        assert m.edge_to_block(m.start, set()) is None  # it knows no way yet
    assert found > 100
