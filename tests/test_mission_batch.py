"""Batched vs independent proposals on synthetic nets and development IDs only."""

from collections import deque
from functools import partial
import random

import numpy as np
import pytest

from bot_mmorpg.plugins.mission import policies, spec
from bot_mmorpg.plugins.mission.skills import A
from devtools import mission_bench, mission_compare

torch = pytest.importorskip("torch")
batch = pytest.importorskip("devtools.mission_batch")


class Tiny(torch.nn.Module):
    """Serial reference uses a real 15-frame window, including repeated frames."""

    def __init__(self):
        super().__init__()
        self.frames = 0
        self.lengths = set()

    def reset_stream(self):
        self.history = deque(maxlen=15)

    def features(self, frames):
        assert frames.dtype == np.uint8 and frames.shape[1:] == (80, 72, 3)
        self.frames += len(frames)
        return (
            torch.from_numpy(frames[:, 4:72:8, 4::8, 0].copy())
            .reshape(len(frames), -1)
            .float()
        )

    def logits(self, features, kinds):
        self.lengths.add(features.shape[1])
        ids = features.sum(-1).long().cumsum(1) + kinds[:, None] + features.shape[1]
        return torch.nn.functional.one_hot(ids % 9, num_classes=9).float()

    def stream(self, frame, kind):
        self.history.append(self.features(frame[None])[0])
        x = torch.stack(list(self.history))[None]
        return self.logits(x, torch.tensor([spec.KINDS.index(kind)]))[0, -1]


def without_latency(report):
    return {k: v for k, v in report.items() if not k.startswith("latency_ms")}


def test_seed_order_retries_and_independent_farming_checks():
    seeds = [3602, 3600, 3601]
    expected = [
        mission_compare.run(policies.ModelPlayer(Tiny(), "batch"), "farm", s)
        for s in seeds
    ]
    got = batch.run_batch(Tiny(), "batch", "farm", seeds, batch_size=2)
    assert list(map(without_latency, got)) == list(map(without_latency, expected))
    assert all(r["reward_checks"] == r["attempts"] for r in got)
    assert any(r["attempts"] == 2 and r["interventions"] for r in got)


def episode(player, *, seed, kind):
    trace = {}
    frames, labels, events = mission_bench.play_episode(
        seed,
        kind,
        policies.Teacher(),
        player,
        beta=0.5,
        rnd=random.Random(seed),
        trace=trace,
    )
    return frames.tobytes(), labels.tobytes(), events.tobytes(), trace


def test_mixed_missions_and_teacher_takeovers_match_serial():
    jobs = [
        partial(episode, seed=3600 + i, kind=kind) for i, kind in enumerate(spec.KINDS)
    ]
    actual = batch.run_jobs(Tiny(), jobs, 3)
    assert actual == [job(policies.ModelPlayer(Tiny(), "student")) for job in jobs]


def test_short_histories_are_not_padded_and_repeated_frames_are_encoded_once():
    net = Tiny()
    frame = np.zeros((80, 72, 3), dtype=np.uint8)

    def repeated(player):
        player.reset("farm")
        actions = [player.act(frame) for _ in range(18)]
        player.reset("fight")
        return actions, player.act(frame)

    jobs = [repeated, repeated]
    expected = repeated(policies.ModelPlayer(Tiny(), "serial"))
    assert batch.run_jobs(net, jobs, 2) == [expected, expected]
    assert net.frames == 1
    assert net.lengths == set(range(1, 16))


def test_uneven_lanes_and_cooldowns_track_applied_actions():
    class Skill(Tiny):
        def logits(self, features, kinds):
            scores = torch.zeros((*features.shape[:2], 9))
            scores[:, :, A["skill"]] = 1
            return scores

    def choose(player):
        player.reset("fight")
        frame = np.zeros((80, 72, 3), dtype=np.uint8)
        assert player.propose(frame) == A["skill"]
        player.commit(A["left"])
        assert player.act(frame) == A["skill"]
        return player.act(frame)

    assert batch.run_jobs(Skill(), [choose, lambda _: 0, choose], 2) == [
        A["attack"],
        0,
        A["attack"],
    ]
    assert batch.run_jobs(Skill(), [], 2) == []
    with pytest.raises(ValueError):
        batch.run_jobs(Skill(), [choose], 0)


def test_errors_release_all_waiters():
    class Broken(Tiny):
        def features(self, frames):
            raise ValueError("encoder failed")

    def fail(_):
        raise ValueError("job failed")

    def act(player):
        player.reset("travel")
        return player.act(np.zeros((80, 72, 3), dtype=np.uint8))

    with pytest.raises(ValueError, match="job failed"):
        batch.run_jobs(Tiny(), [act, fail], 2)
    with pytest.raises(ValueError, match="encoder failed"):
        batch.run_jobs(Broken(), [act, act], 2)
