"""Offline checks for the temporal prototype. No installed Xonotic or checkpoint needed."""

import math
import threading
import time
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
from devtools.xonotic_fighter import fighter  # noqa: E402
from devtools.xonotic_fighter.temporal.motor import Motor, camera_error  # noqa: E402
from devtools.xonotic_fighter.temporal.vision import ArenaVision, Prediction  # noqa: E402


def observation(screen=0, team=0, person=1, cell=40, ally=False):
    state = torch.full((1, 4), -10.0)
    state[0, screen] = 10
    identity = torch.full((1, 3), -10.0)
    identity[0, team] = 10
    dense = torch.full((1, 7, 45, 80), -10.0)

    def put(index, color):
        dense[0, 0, 22, index] = 10
        dense[0, color + 1, 22, index] = 10
        dense[0, 3:, 22, index] = torch.tensor([-7, 0, -2.5, -1.5])

    if person is not None:
        put(cell, person)
    if ally:
        put(38, team)
    return Prediction(state, identity, dense, dense.clone(), torch.ones(1, 32, 12, 20))


@pytest.mark.parametrize("team", [0, 1])
def test_both_team_colors_and_no_shooting_through_a_teammate(team):
    motor = Motor()
    good = observation(team=team, person=1 - team)
    assert not motor.decide(good, 1.0).fire
    assert motor.decide(good, 1.1).fire
    assert not motor.decide(
        observation(team=team, person=1 - team, ally=True), 1.2
    ).fire
    assert not motor.decide(observation(team=team, person=team), 1.3).fire


@pytest.mark.parametrize("screen", [1, 2, 3])
def test_no_input_during_death_overlay_and_unknown_then_reconfirm(screen):
    motor = Motor()
    motor.decide(observation(), 1)
    assert motor.decide(observation(), 1.1).fire
    assert motor.decide(observation(screen=screen), 1.2) == fighter.Act()
    assert motor.state is None
    assert not motor.decide(observation(), 1.3).fire


def test_memory_alone_cannot_fire():
    motor = Motor()
    motor.decide(observation(), 1)
    stale = observation()._replace(local=observation(person=None).local)
    assert not motor.decide(stale, 1.1).fire
    assert not motor.decide(observation(team=2), 1.2).fire
    assert motor.state is None


def test_invalid_and_stale_frames_release_all_commands():
    motor = Motor()
    motor.decide(observation(), 1)
    assert motor.step(None, None, time.perf_counter() - 0.5) == fighter.Act()
    assert motor.state is None
    data = observation()
    data.local[0, 0, 22, 40] = math.nan
    assert motor.decide(data, 2) == fighter.Act()
    assert motor.state is None


def test_perspective_and_turn_sign():
    assert camera_error(0.5, 0.5) == pytest.approx((0, 0))
    assert camera_error(0.875, 0.5) == pytest.approx((45, 0))
    assert camera_error(0.5, 0)[1] < 0
    right = Motor().decide(observation(cell=72), 10)
    assert 0 < right.yaw <= fighter.FAST and not right.fire


def test_step_rejects_duplicate_and_long_gap(monkeypatch):
    stamp = [1.0]
    monkeypatch.setattr(time, "perf_counter", lambda: stamp[0])
    motor = Motor()

    def model(x, motion, previous):
        return observation()

    x = torch.zeros(1, 3, 180, 320)
    assert not motor.step(model, x, 1.0).fire
    stamp[0] = 1.1
    assert motor.step(model, x, 1.1).fire
    assert motor.step(model, x, 1.1) == fighter.Act()
    stamp[0] = 1.2
    motor.step(model, x, 1.2)
    stamp[0] = 1.6
    assert motor.step(model, x, 1.6) == fighter.Act()


def test_model_shapes_temporal_reset_and_gradients():
    torch.manual_seed(7)
    model = ArenaVision()
    rgb = torch.rand(1, 3, 180, 320) * 2 - 1
    motion = torch.zeros(1, 3)
    first = model(rgb, motion)
    assert first.local.shape == first.fused.shape == (1, 7, 45, 80)
    assert first.memory.shape == (1, 32, 12, 20)
    second = model(rgb, motion, first.memory)
    assert not torch.equal(first.fused, second.fused)
    assert torch.equal(first.local, second.local)
    assert torch.equal(model(rgb, motion).fused, first.fused)
    assert torch.equal(model(rgb, motion, temporal=False).fused, first.local)
    loss = sum(x.square().mean() for x in second)
    loss.backward()
    assert all(
        p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters()
    )


def test_unresolvable_crowd_neutralizes_previous_fire():
    motor = Motor()
    motor.decide(observation(), 1)
    assert motor.decide(observation(), 1.1).fire
    crowd = observation()
    crowd.local[0, 0].fill_(9.0)
    assert motor.decide(crowd, 1.2) == fighter.Act()
    assert motor.state is None


def test_slow_forward_result_does_not_dispatch(monkeypatch):
    stamps = iter([1.0, 1.3])
    monkeypatch.setattr(time, "perf_counter", lambda: next(stamps))
    motor = Motor()
    motor.decide(observation(), 0.9)
    frame = torch.zeros(1, 3, 180, 320)
    assert motor.step(lambda *_: observation(), frame, 1.0) == fighter.Act()
    assert motor.state is None


def test_result_matches_game_adapter_without_opening_a_window(monkeypatch):
    import dataclasses

    monkeypatch.syspath_prepend(str(Path(fighter.__file__).parent))
    import fight_env

    match = fight_env.Match.__new__(fight_env.Match)
    match.acting = threading.Lock()
    sent = []
    match.held, match.factor = {}, 1.0
    match.console = lambda *commands: sent.extend(commands)
    motor = Motor()
    for i, screen in enumerate([0, 0, 2]):
        action = motor.decide(observation(screen=screen), i * 0.1)
        match.act(**dataclasses.asdict(action))
    assert sent.index("+fire") < sent.index("-fire")
    assert not any(match.held.get(name, False) for name in fight_env.KEYS)
    assert sent[-2:] == ["cl_yawspeed -0.0", "cl_pitchspeed 0.0"]


@pytest.mark.parametrize("head", ["local", "fused"])
@pytest.mark.parametrize("opponent_probability", [0.01, 0.90])
def test_adjacent_weaker_ally_or_uncertain_peak_vetoes_fire(head, opponent_probability):
    motor = Motor()
    motor.decide(observation(), 1)
    frame = observation()
    prediction = getattr(frame, head)
    # A weaker center in the next cell used to disappear in the 3x3 max pool.
    neighbor = prediction[0, :, 22, 39]
    neighbor.copy_(prediction[0, :, 22, 40])
    neighbor[0] = 9
    neighbor[1] = math.log(1 - opponent_probability)
    neighbor[2] = math.log(opponent_probability)
    assert not motor.decide(frame, 1.1).fire


def test_reacquisition_requires_two_consecutive_live_confirmations():
    motor = Motor()
    motor.decide(observation(), 1)
    assert motor.decide(observation(), 1.1).fire
    memory_only = observation()._replace(local=observation(person=None).local)
    assert not motor.decide(memory_only, 1.2).fire
    assert not motor.decide(observation(), 1.3).fire
    assert motor.decide(observation(), 1.4).fire


def test_lower_marks_shoot_at_a_less_sure_enemy_but_never_through_an_ally():
    unsure = observation()
    ally = observation(ally=True)
    for o in (unsure, ally):
        for t in (o.local, o.fused):
            t[0, 0, 22] = torch.where(
                t[0, 0, 22] > 0, 0.4, t[0, 0, 22]
            )  # about 60% sure
    for marks, shoots in (({}, False), ({"aim": 0.4, "fire": 0.5}, True)):
        motor = Motor(**marks)
        motor.decide(unsure, 1)
        assert motor.decide(unsure, 1.1).fire is shoots
        assert not motor.decide(ally, 1.2).fire
    with pytest.raises(ValueError):
        Motor(aim=0.2)
    with pytest.raises(ValueError):
        Motor(aim=0.7, fire=0.5)


def test_preparing_ahead_keeps_the_same_order_and_shows_errors():
    from devtools.xonotic_fighter.temporal.learn import ahead

    a, b = np.random.default_rng(3), np.random.default_rng(3)
    made = ahead(lambda: a.random())
    assert [next(made) for _ in range(20)] == [b.random() for _ in range(20)]
    made.close()
    with pytest.raises(ZeroDivisionError):
        next(ahead(lambda: 1 / 0))


def test_the_sharp_rule_beats_the_first_one_in_the_small_world():
    import sys

    sys.path.insert(
        0,
        str(Path(__file__).resolve().parents[1] / "devtools/xonotic_fighter/diagnose"),
    )
    import aim_simulation as sim

    first = sim.table(sim.fr.Fighter, age=0.05, work=0.035)
    sharp = sim.table(sim.fr.Sharp, age=0.05, work=0.035)
    assert sharp[0] > 3 * first[0] and sharp[1] > first[1]


def test_the_view_is_level_again_after_a_fight():
    rule, tilt, act, t = fighter.Sharp(1), 0.0, fighter.Act(), 0.0
    for k in range(40):
        seen = [fighter.Seen(False, 0.5, 0.9, 0.2)] if k < 5 else []
        t, tilt = t + 0.1, tilt + act.pitch * 0.1
        if k == 5:
            assert tilt > 20
        act = rule.act(seen, t)
    assert abs(tilt) < 5


def test_a_missed_look_keeps_turning_but_never_shoots():
    rule = fighter.Sharp(1)
    for k in range(6):
        last = rule.act([fighter.Seen(False, 0.7, 0.5, 0.2)], 0.1 * k)
    after = rule.act([], 0.6)
    assert last.yaw > 0 and after.yaw > 0 and not after.fire


def test_after_a_stop_the_tilt_is_kept_and_after_a_death_it_is_gone():
    motor = Motor()
    motor.walk.tilt = 30.0
    motor.decide(observation(screen=2), 1.0)
    assert motor.walk.turned(2.0)[1] == 30.0
    motor.decide(observation(screen=1), 1.1)
    assert motor.walk.turned(2.0)[1] == 0.0


def test_the_second_look_must_be_at_the_same_enemy():
    rule = fighter.Sharp(1)
    rule.act([fighter.Seen(False, 0.5, 0.5, 0.2)], 1.0)
    first = rule.track
    assert not rule.same(None)
    rule.act([fighter.Seen(False, 0.52, 0.5, 0.2)], 1.1)
    assert rule.same(first)
    rule.act([fighter.Seen(False, 0.95, 0.5, 0.2)], 1.2)
    assert not rule.same(first)


def test_a_lost_enemy_is_followed_to_where_he_was():
    rule, facing, act = fighter.Sharp(1), 0.0, fighter.Act()
    for k in range(30):
        facing += act.yaw * 0.1
        seen = [fighter.Seen(False, 0.9, 0.5, 0.1)] if k == 0 else []
        act = rule.act(seen, 0.1 * k)
        assert not act.fire
        if 8 < k < 28:
            assert act.forward and abs(facing - fighter.angles(0.9, 0.5)[0]) < 12


def test_looking_around_turns_once_and_keeps_the_direction():
    rule, facing, act, x, y, seen = fighter.Sharp(1), 0.0, fighter.Act(), 0.0, 0.0, []
    rule.look, rule.SCAN, rule.next_look = 1e9, 3.0, 3.0
    for k in range(150):
        facing += act.yaw / 15
        a = math.radians(facing)
        ahead, aside = act.forward - act.back, act.right - act.left
        n = max(1, math.hypot(ahead, aside)) * 15
        x += (ahead * math.sin(a) + aside * math.cos(a)) / n
        y += (ahead * math.cos(a) - aside * math.sin(a)) / n
        act = rule.act([], k / 15)
        seen.append(facing)
    assert 330 < max(abs(f) for f in seen)
    assert y > 7 and abs(x) < 1.5


def test_an_ally_on_the_way_of_the_turning_crosshair_blocks_the_shot():
    from devtools.xonotic_fighter.temporal.motor import Detection

    ally = Detection(0.60, 0.5, 0.02, 0.1, 0.9, 0.1)
    assert not ally.on_the_way((0.5, 0.5), 0.035)
    assert ally.on_the_way((0.70, 0.5), 0.035) and ally.on_the_way((0.58, 0.5), 0.035)
    assert not ally.on_the_way((0.30, 0.5), 0.035)


def test_shoots_when_the_crosshair_arrives_not_when_it_was_there():
    rule = fighter.Sharp(1)
    rule.track = (0.95, 5.0, 0.0, 0.2, 0.0)  # he stands 5 degrees to the right
    rule.asked = [(0.0, 0.0, 0.0, 0), (0.95, 50.0, 0.0, 0)]
    hit, there = rule.shot(1.0)  # 0.1 s of turning: 5 degrees
    assert hit and 0.52 < there[0] < 0.55
    rule.asked = [(0.0, 0.0, 0.0, 0), (0.95, -50.0, 0.0, 0)]
    assert not rule.shot(1.0)[0]
