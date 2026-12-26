"""Model memory follows the frames and cooldowns follow the commands sent."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from bot_mmorpg.plugins.mission import manager, policies, spec
from bot_mmorpg.plugins.mission.skills import A, SkillManager
from bot_mmorpg.plugins.mission.world import ACTIONS, EVENTS, SKILL_CD, MissionWorld
from devtools import mission_bench as bench


class AlwaysSkill:
    def eval(self):
        return self

    def to(self, device):
        return self

    def reset_stream(self):
        self.seen = []

    def stream(self, frame, kind):
        self.seen.append(frame.copy())
        return np.array([a == "skill" for a in ACTIONS])


def model():
    pytest.importorskip("torch")
    return policies.ModelPlayer(AlwaysSkill(), "always_skill")


def test_dagger_trace_replays_every_teacher_and_student_frame(monkeypatch, tmp_path):
    player = model()
    monkeypatch.setattr(bench, "student", lambda arch, path: player)
    bench.cmd_dagger(
        SimpleNamespace(
            out=tmp_path, arch="fake", model=None, seed=3, first=0, episodes=1, beta=0.5
        )
    )
    ((frames, labels, events, kind),) = bench.load([tmp_path])
    np.testing.assert_array_equal(frames, player.net.seen)
    world, teacher, skills = MissionWorld(), policies.Teacher(), SkillManager()
    teacher.reset(bench.KINDS[kind])
    with np.load(tmp_path / "farm-300.npz", allow_pickle=False) as data:
        assert set(data["driver"]) == {"teacher", "student"}
        frame = world.reset(int(data["seed"]))
        for i, image in enumerate(frames):
            np.testing.assert_array_equal(frame, image)
            assert labels[i] == teacher.act(image, world)
            proposal = skills.check(A["skill"])
            assert data["proposal"][i] == proposal
            sent = labels[i] if data["driver"][i] == "teacher" else proposal
            assert data["executed"][i] == sent
            frame, _, _, info = world.step(sent)
            skills.tick(sent)
            np.testing.assert_array_equal(
                events[i], [e in info["events"] for e in EVENTS]
            )


def test_recovery_keeps_stream_and_cooldowns_in_sync(monkeypatch):
    player = model()
    monkeypatch.setattr(manager, "NO_PROGRESS", 1)
    limits = spec.Limits(max_attempts=1, max_steps=5)
    result = manager.MissionManager().run(spec.MissionSpec("farm", 1, limits), player)
    assert result.to_dict()["interventions"] > 0
    assert len(player.net.seen) == 5
    assert player.skills.skill_rest == SKILL_CD - 4


def test_expired_decision_is_never_sent_or_committed(monkeypatch):
    player = model()
    now = [0.0]
    monkeypatch.setattr(manager, "time", SimpleNamespace(perf_counter=lambda: now[0]))
    propose = player.propose

    def slow(frame):
        now[0] = 2.0
        return propose(frame)

    monkeypatch.setattr(player, "propose", slow)
    limits = spec.Limits(max_seconds=1)
    result = (
        manager.MissionManager()
        .run(spec.MissionSpec("farm", 1, limits), player)
        .to_dict()
    )
    assert result["status"] == "time_budget"
    assert result["actions_used"] == player.skills.skill_rest == 0


@pytest.mark.parametrize("replay", [True, False])
def test_event_replay_uses_and_reports_selected_split(tmp_path, monkeypatch, replay):
    torch = pytest.importorskip("torch")
    from bot_mmorpg.plugins.mission import temporal

    class FakeNet(torch.nn.Module):
        size = (8, 8)

        def forward(self, x):
            return torch.ones((1, 2, len(EVENTS)))

    seen = []

    def episode(seed, kind, teacher):
        seen.append(seed)
        return (
            np.zeros((2, 8, 8, 3), np.uint8),
            None,
            np.ones((2, len(EVENTS)), np.uint8),
        )

    monkeypatch.setattr(temporal, "EventNet", lambda *a, **kw: FakeNet())

    def train(net, *args, **kwargs):
        assert not replay
        return net

    checkpoint = tmp_path / "saved.pt"
    torch.save(FakeNet().state_dict(), checkpoint)
    monkeypatch.setattr(bench, "train", train)
    monkeypatch.setattr(bench, "play_episode", episode)
    out = tmp_path / "events.json"
    bench.cmd_events(
        SimpleNamespace(
            threads=torch.get_num_threads(),
            data=str(tmp_path),
            size=(8, 8),
            grid=1,
            epochs=0,
            seed=0,
            model=checkpoint if replay else None,
            test="v2",
            out=out,
        )
    )
    assert out.with_suffix(".pt").exists() == (not replay)
    assert seen == list(range(1900, 1960))
    assert json.loads(out.read_text())["test_seeds"] == [1900, 1959]


def test_real_tcn_observes_teacher_driven_steps_and_resets():
    import random

    pytest.importorskip("torchvision")
    from bot_mmorpg.plugins.mission import temporal

    net = temporal.PlayNet("mnv3_tcn", size=(160, 144), grid=3)
    player = policies.ModelPlayer(net, "tcn")
    trace = {}
    frames, labels, _ = bench.play_episode(
        121,
        "farm",
        policies.Teacher(),
        player,
        beta=1.0,
        rnd=random.Random(3),
        trace=trace,
    )
    assert len(net._cache) == min(15, len(frames))
    np.testing.assert_array_equal(trace["executed"], labels)
    assert set(trace["driver"]) == {"teacher"}
    player.reset("fight")
    assert len(net._cache) == 0
