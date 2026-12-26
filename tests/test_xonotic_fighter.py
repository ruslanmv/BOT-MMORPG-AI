"""The fighter's match control without the game: labels, where fighters are in the picture, keys."""

import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "devtools" / "xonotic_fighter"


def _env():
    sys.path.insert(0, str(HERE))
    return importlib.import_module("fight_env")


def test_fighters_are_found_in_the_picture_as_enemy_or_ally():
    fe = _env()
    text = (
        "BM 12.5 1 0 5 100 '0 0 0' '0 90 0' '0 0 0' 40 10 2 1\n"
        "BO 2 5 0 '0 400 0' '-16 -16 -24' '16 16 45' 1\n"
        "BO 3 14 0 '200 400 0' '-16 -16 -24' '16 16 45' 1\n"
        "BO 4 14 0 '0 -400 0' '-16 -16 -24' '16 16 45' 0\n"
    )
    me, others = fe.parse(text)
    assert (me.hurt_enemies, me.hurt_allies, me.kills, me.team_kills) == (40, 10, 2, 1)
    assert [o.ally for o in others] == [True, False, False]
    left, _, right, _ = others[0].box
    assert abs((left + right) / 2 - 0.5) < 0.01  # straight ahead
    assert (
        others[1].box[0] > 0.55
    )  # looking north, a fighter in the east is on the right
    assert others[2].box is None  # behind us


def test_looking_down_moves_fighters_up_in_the_picture():
    fe = _env()
    assert (
        fe.project((0, 0, 0), 20, 0, (300, 0, 0))[1]
        < fe.project((0, 0, 0), 0, 0, (300, 0, 0))[1]
    )


def test_keys_are_sent_once_and_let_go():
    fe = _env()
    m = fe.Match.__new__(fe.Match)
    m.held, sent = {}, []
    m.console = lambda *c, **k: sent.append(c)
    m.act(forward=True, fire=True, yaw=30)
    m.act(forward=True)
    assert "+forward" in sent[0] and "+fire" in sent[0] and "cl_yawspeed -30.0" in sent[0]  # fmt: skip
    assert "-fire" in sent[1] and "+forward" not in sent[1]
