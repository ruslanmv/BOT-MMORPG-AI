"""Harder made-up chases for leave.py: ``python devtools/survival/chases.py fast|two|archer``. Prints health at the end of the run,
health 15 seconds later, and whether it got away. Needs pytest."""

import sys
import tempfile
import pathlib
import numpy as np

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "tests")]
import pytest  # noqa: E402
import test_outdoor_drive as T  # noqa: E402

kind = sys.argv[1]
m = pytest.MonkeyPatch()
H = T.Hunted


class Two(H):
    """a second enemy from the other side; shares the health"""

    def __init__(s, w, **k):
        super().__init__(w, **k)
        s.b = H(w, **k)

    def tick(s):
        new = s.b.at is None
        super().tick()
        s.b.hp = s.hp
        s.b.tick()
        s.hp = s.b.hp
        if new and s.b.at is not None:
            s.b.at = s.w.pos - np.array([3.0, 0.0])
            s.b.home = s.b.at.copy()

    def bars(s):
        return super().bars() + s.b.bars()


class Archer(H):
    """hits from up to 12 pixels, does not come closer"""

    def tick(s):
        super().tick()
        if (
            s.at is not None
            and 4 <= np.hypot(*(s.w.pos - s.at)) < 12
            and s.w.t >= s.next
        ):
            s.hp -= 0.1
            s.next = s.w.t + 2.5


kw = {"fast": dict(speed=1.0), "two": dict(speed=0.8), "archer": dict(speed=0.0)}[kind]
m.setattr(T, "Hunted", {"fast": H, "two": Two, "archer": Archer}[kind])
r = []
for seed in range(31, 37):
    w, f, s = T._hunted(pathlib.Path(tempfile.mkdtemp()), m, seed, **kw)
    a = f.hp
    for _ in range(150):
        w.go(0.1)
        f.tick()
    r.append(
        (
            round(a, 1),
            round(f.hp, 1),
            s["walked_away"][0]["away"] if s.get("walked_away") else s["stopped"][:40],
        )
    )
print(kind, r, flush=True)
