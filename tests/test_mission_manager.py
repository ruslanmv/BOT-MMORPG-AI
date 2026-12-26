"""AI Mission Manager (owner, 2026-12-26): missions within limits, memory that survives a crash, recovery, checks."""

import json

import pytest

from bot_mmorpg.plugins.mission import manager as M
from bot_mmorpg.plugins.mission import policies as P
from bot_mmorpg.plugins.mission import report as R
from bot_mmorpg.plugins.mission import spec as S
from bot_mmorpg.plugins.mission.memory import MissionMemory
from bot_mmorpg.plugins.mission.navigation import StuckDetector, Waypoints, path
from bot_mmorpg.plugins.mission.skills import A, SkillManager
from bot_mmorpg.plugins.mission.world import ACTIONS, EVENTS, MissionWorld


def test_the_world_is_the_same_for_the_same_seed_and_reports_events():
    a, b = MissionWorld(), MissionWorld()
    assert (a.reset(7) == b.reset(7)).all()
    seen = set()
    for i in range(300):
        _, _, done, info = a.step(i % len(ACTIONS))
        b.step(i % len(ACTIONS))
        seen |= set(info["events"])
        assert set(info["events"]) <= set(EVENTS)
        if done:
            break
    assert (a.render() == b.render()).all() and seen


@pytest.mark.parametrize("kind,target", [("farm", 6), ("fight", 4), ("travel", 3)])
def test_the_teacher_completes_every_kind_of_mission(kind, target):
    rs = [
        M.MissionManager()
        .run(S.MissionSpec(kind, target, seed=s), P.Teacher())
        .to_dict()
        for s in range(5)
    ]
    summ = R.summary(rs)
    assert (
        summ["completion_rate"] == 1.0
        and summ["budget_violations"] == 0
        and summ["reward_verification"] == 1.0
    )


def test_limits_are_never_exceeded():
    spec = S.MissionSpec(
        "farm",
        999,
        S.Limits(max_attempts=2, max_steps=40, max_seconds=60, max_actions=55),
        seed=3,
    )
    r = M.MissionManager().run(spec, P.RandomPlayer(0)).to_dict()
    assert (
        not r["completed"]
        and r["actions_used"] <= 55
        and r["attempts"] <= 2
        and r["budget_violations"] == 0
    )
    assert r["status"] in ("action_budget", "out_of_attempts")


def test_bad_missions_are_refused():
    for bad in (
        S.MissionSpec("dance", 3),
        S.MissionSpec("farm", 0),
        S.MissionSpec("farm", 3, S.Limits(max_steps=10**9)),
    ):
        with pytest.raises(S.MissionError):
            bad.validate()
    assert (
        S.MissionSpec.from_dict(
            {"kind": "travel", "target": 2, "limits": {"max_steps": 50}}
        ).limits.max_steps
        == 50
    )


def test_memory_survives_a_crash_and_the_mission_carries_on(tmp_path):
    mem = tmp_path / "mission.json"
    spec = S.MissionSpec("farm", 6, seed=11)

    class Crash(P.Teacher):
        n = 0

        def act(self, frame, world=None):
            Crash.n += 1
            if Crash.n == 25:
                raise KeyboardInterrupt("power cut")
            return super().act(frame, world)

    with pytest.raises(KeyboardInterrupt):
        M.MissionManager(memory_path=mem).run(spec, Crash())
    saved = json.loads(mem.read_text())
    assert 0 < saved["progress"] < 6 and saved["status"] == "running"
    r = M.MissionManager(memory_path=mem).run(spec, P.Teacher()).to_dict()
    assert r["completed"] and MissionMemory.load(mem).data["status"] == "done"
    assert r["attempts"] == 2  # the crashed try counts, then one more


def test_a_failed_try_is_followed_by_a_new_one_keeping_progress():
    class Weak(P.Teacher):  # gathers, but never fights back: monsters win sometimes
        def act(self, frame, world=None):
            a = super().act(frame, world)
            return A["stay"] if a in (A["attack"], A["skill"], A["dodge"]) else a

    rs = [M.MissionManager().run(S.MissionSpec("farm", 12, S.Limits(max_attempts=6, max_steps=120), seed=s), Weak()).to_dict() for s in range(6)]  # fmt: skip
    multi = [r for r in rs if r["attempts"] > 1]
    assert multi and all(
        r["progress"] >= sum(a["gained"] for a in r["attempt_log"][:-1]) for r in multi
    )


def test_stuck_detection_and_recovery():
    st = StuckDetector(patience=3)
    import numpy as np

    f = np.zeros((10, 10, 3), np.uint8)
    assert [st.update(f) for _ in range(4)] == [False, False, False, True]

    class Wall(P.Policy):
        name = "wall"

        def act(self, frame, world=None):
            return A["up"]  # walks into the top edge forever

    from bot_mmorpg.plugins.mission.world import WorldConfig

    calm = M.MissionManager(world_factory=lambda: MissionWorld(WorldConfig(monsters=0)))
    r = calm.run(
        S.MissionSpec("travel", 3, S.Limits(max_attempts=1, max_steps=120), seed=2),
        Wall(),
    ).to_dict()
    assert (
        r["interventions"] >= 1
        and r["attempt_log"][0]["recoveries"] == r["interventions"]
    )


def test_skill_manager_dodges_wind_ups_and_never_wastes_a_resting_skill():
    sk = SkillManager()
    assert sk.fight([((0, 1), 3, True)]) == A["dodge"]
    sk.tick(A["dodge"])
    assert sk.fight([((0, 1), 3, True)]) == A["skill"]  # dodge resting: hit hard
    sk.tick(A["skill"])
    assert sk.check(A["skill"]) == A["attack"] and sk.check(A["dodge"]) == A["stay"]
    assert sk.fight([]) is None


def test_paths_and_waypoints():
    assert path(3, {(1, 0), (1, 1)}, (0, 0), (2, 0)) == [
        (0, 1),
        (0, 2),
        (1, 2),
        (2, 2),
        (2, 1),
        (2, 0),
    ]
    assert path(3, {(1, 0), (1, 1), (1, 2)}, (0, 0), (2, 0)) is None
    w = Waypoints([(0, 1), (0, 2)])
    assert w.update((0, 1)) and w.current == (0, 2) and not w.update((0, 1))


def test_networks_play_in_streaming_mode():
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    from bot_mmorpg.plugins.mission.temporal import EventNet, PlayNet, to_input

    w = MissionWorld()
    f = w.reset(1)
    for arch in ("mnv3", "mnv3_tcn"):
        net = PlayNet(arch).eval()
        with torch.no_grad():
            out = net(to_input(f[None, None]), torch.tensor([0]))
            assert out.shape == (1, 1, len(ACTIONS))
            for _ in range(3):
                assert net.stream(f, "fight").shape == (len(ACTIONS),)
    ev = EventNet().eval()
    with torch.no_grad():
        assert ev(to_input(f[None, None])).shape == (1, 1, len(EVENTS))
    r = (
        M.MissionManager()
        .run(
            S.MissionSpec("travel", 1, S.Limits(max_attempts=1, max_steps=5)),
            P.ModelPlayer(PlayNet("mnv3"), "mnv3"),
        )
        .to_dict()
    )
    assert r["actions_used"] <= 5 and r["latency_ms_p50"] > 0


def test_the_manager_plays_only_games_the_permissions_allow():
    spec = S.MissionSpec("travel", 1, S.Limits(max_attempts=1, max_steps=5))
    for gid, kw in (
        ("fortnite", {"owner_named": True}),
        ("genshin_impact", {"switched_on": True}),
        ("some_game", {}),
    ):
        with pytest.raises(PermissionError):
            M.MissionManager(game_id=gid, **kw).run(spec, P.RandomPlayer())
    assert (
        M.MissionManager(game_id="some_game", switched_on=True)
        .run(spec, P.RandomPlayer())
        .to_dict()["actions_used"]
        <= 5
    )
    assert (
        M.MissionManager(game_id="genshin_impact", owner_named=True)
        .run(spec, P.RandomPlayer())
        .to_dict()
    )


def test_a_mission_without_a_save_file_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = M.MissionManager().run(
        S.MissionSpec("travel", 1, S.Limits(max_attempts=1, max_steps=20)), P.Teacher()
    )
    assert r.to_dict()["completed"] and list(tmp_path.iterdir()) == []
    mem = MissionMemory(None, {})
    mem.save()  # no file, no error
