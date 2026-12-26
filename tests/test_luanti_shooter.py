"""Luanti shooter (devtools/luanti_shooter): the sense of real steps, the map in the head, and sparing friends."""

import importlib
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

HERE = Path(__file__).resolve().parents[1] / "devtools" / "luanti_shooter"
NAMES = ("game", "nav", "steps", "player")


def load():
    """Short module names are used by other dev tools too: load ours, then give the names back."""
    before = {n: sys.modules.pop(n) for n in NAMES if n in sys.modules}
    sys.path.insert(0, str(HERE))
    try:
        return [importlib.import_module(n) for n in ("nav", "steps", "player")]
    finally:
        sys.path.remove(str(HERE))
        for n in NAMES:
            sys.modules.pop(n, None)
        sys.modules.update(before)


nav, steps, pl = load()


def wall_picture(st, x, z, wall_z=6.0):
    """A big wall with a pattern in front of us, looking north from (x, z): small picture and distances."""
    d = st.dirs
    far = (wall_z - z) / np.maximum(d[..., 2], 0.05)
    px, py = x + d[..., 0] * far, d[..., 1] * far
    return (
        128 + 60 * np.sin(px * 3.1) * np.cos(py * 2.3) + 30 * np.sin(px * 7.7 + py * 5)
    ).astype(np.float32), far.astype(np.float32)


@pytest.mark.parametrize("part", [(1, 1), (1, 0), (0, 0)])
def test_steps_sees_which_part_of_the_step_happened(part):
    st, x, z, got = steps.Steps(), 0.0, 0.0, None
    for i in range(12):
        small, far = wall_picture(st, x, z)
        got = st.step(
            i / 12,
            small,
            far,
            0.0,
            0.0,
            0.0 if i == 0 else 0.23,
            0.0 if i == 0 else 0.23,
        )
        x, z = x + 0.23 * part[0], z + 0.23 * part[1]
    assert got == part


def test_map_counts_only_real_steps():
    m = nav.Map()
    for _ in range(10):
        m.walk({"w"}, 45.0, 0.1, part=(1, 0))
    assert m.z == 0 and m.x == pytest.approx(
        nav.WALK * math.sin(math.radians(45)), abs=1e-6
    )


def test_nowhere_left_means_look_again():
    m = nav.Map()
    m.known[:] = True
    m.score[:] = 2.0
    assert m.way(None) == []
    m.forget_far()
    assert m.way(None)


def test_someone_needs_the_enemy_vote():
    friend = pl.Someone(0, 0, 10, 0.05, 0.0)
    enemy = pl.Someone(0, 0, 10, 0.95, 0.0)
    for k in range(1, 6):
        friend.see(0, 0, 10, 0.05, k / 12)
        enemy.see(0, 0, 10, 0.95, k / 12)
    assert enemy.vote > pl.P["enemy_vote"] > friend.vote
