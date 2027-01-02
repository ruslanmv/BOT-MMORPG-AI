"""The physics that the SuperTux player gets: will Tux and an enemy touch during this choice?"""

import numpy as np
import pytest

torch = pytest.importorskip("torch")


def test_contact_knows_who_will_be_touched_and_from_where(monkeypatch):
    monkeypatch.setenv("TUX_PIT", "1")
    from devtools.supertux_player import dream

    def touch(dx, dy, vx=0.0, vy=0.0, ground=1, move=0):
        foe = np.array(
            [[100 + dx, 84 + dy, 0, 0, 0, 1, 1, 0, 1]], np.float32
        )  # pixels; Tux stands at 100, 100
        one = lambda v: np.array([v], np.float32)  # noqa: E731
        nums = dream.nums_of(one(100), one(100), one(vx), one(vy), ground, 0, 0, np.array([0]), np.array([move]), foe)  # fmt: skip
        return dream.contact(torch.from_numpy(nums))[0, : dream.TOUCH].numpy()

    low, hit, when, *_ = touch(45, 0, vx=320)  # runs into it
    assert hit == 1 and 0 < when < 1 and low < 0
    assert touch(45, 0)[1] == 0  # stands still
    assert touch(45, 0, vx=-320)[1] == 0  # runs away
    fall = touch(0, 50, vy=480, ground=0)
    assert fall[1] == 1 and fall[4] > 0.5  # lands on top of it
    jump = [i for i, m in enumerate(dream.MOVES) if m == dream.JUMP][0]
    assert touch(0, -50, move=jump)[1] == 1  # jumps up into it
    assert touch(0, -50)[1] == 0
