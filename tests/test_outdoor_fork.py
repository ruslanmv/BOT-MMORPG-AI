"""The fork test itself is fair: the dead end is closed, the other branch leads out, and the scorer counts right."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map"
sys.path[:0] = [str(ROOT / "checks"), str(ROOT), str(ROOT.parent / "pc_control")]
import fork_memory as fm  # noqa: E402


def _go(w, to, seconds=90.0):
    for _ in range(int(seconds * 10)):
        d = np.asarray(to, float) - w.pos
        if np.hypot(*d) < 2:
            break
        w._t += 0.1
        w.walk(np.arctan2(d[0], -d[1]), 0.1)
    return np.hypot(*(np.asarray(to, float) - w.pos)) < 2


@pytest.mark.parametrize("seed", range(1, 9))
def test_one_branch_leads_out_and_the_other_ends_at_a_cliff(seed):
    w = fm.Fork(seed)
    assert _go(w, w.fork) and _go(w, w.end) and w.entries == 1 and w.open_at is None
    beyond = w.end + (w.end - w.fork) / np.hypot(*(w.end - w.fork)) * 40
    assert not _go(w, beyond, 30)  # the cliff holds
    assert _go(w, w.end) and _go(w, w.fork) and w.dead_s > 20
    assert w.entries == 1 and not w.inside
    assert not _go(w, w.open, 5) and _go(w, w.open) and w.open_at is not None


def test_the_cliffs_are_not_on_the_minimap_and_the_dead_end_has_the_road():
    w = fm.Fork(3)
    road = lambda p: w.im[tuple(np.round(p).astype(int)[::-1])].tolist()  # noqa: E731
    assert road((w.fork + w.end) / 2) == [110, 160, 160]
    assert road((w.fork + w.open) / 2) != [110, 160, 160]
    assert not w.water.any()


def test_going_in_again_counts_again():
    w = fm.Fork(2)
    _go(w, w.fork), _go(w, w.end), _go(w, w.fork), _go(w, w.end)
    assert w.entries == 2
