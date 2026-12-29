"""The default renderer hides items under the avatar."""

import pytest

from bot_mmorpg.plugins.mission.skills import A
from bot_mmorpg.plugins.mission.world import MissionWorld
from devtools.mission_pixels import PixelPlanner, bag_count, read_cells
from devtools.mission_compare import run


def test_herb_is_hidden_then_collected_once():
    w = MissionWorld()
    w.reset(108)
    w.s.agent = (4, 4)
    w.s.monsters = []
    w.s.herbs = [(4, 5)]
    w.s.walls = frozenset()
    pl = PixelPlanner()
    pl.reset("farm")
    move = pl.act(w.render())
    assert move == A["right"]
    frame, *_ = w.step(move)
    assert pl.act(frame) == A["gather"]
    # A pause or interrupted pickup has no effect on belief.
    assert pl.act(frame) == A["gather"]
    frame, *_ = w.step(A["gather"])
    assert bag_count([frame]) == 1
    assert pl.act(frame) != A["gather"]


def test_screen_only_boundary():
    w = MissionWorld()
    frame = w.reset(125)
    pl = PixelPlanner()
    pl.reset("farm")
    with pytest.raises(ValueError, match="privileged"):
        pl.act(frame, w)
    with pytest.raises(ValueError):
        read_cells(frame[:-1])
    frame[4, 4] = [0, 0, 1]
    with pytest.raises(ValueError, match="palette"):
        read_cells(frame)


@pytest.mark.parametrize("kind", ["farm", "fight", "travel"])
def test_visual_player_can_finish_a_development_mission(kind):
    data = run(PixelPlanner(), kind, 2900)
    assert data["one_attempt_goal"] and data["completed"]
    assert data["budget_violations"] == data["step_violations"] == 0
    if kind == "farm":
        assert data["reward_verified"] == data["reward_checks"] == 1
    else:
        assert data["reward_checks"] is None
