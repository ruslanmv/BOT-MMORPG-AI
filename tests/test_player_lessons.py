"""Small adapters exercise the complete script/recording boundary without a game."""

from dataclasses import replace

import numpy as np
import pytest

from bot_mmorpg.plugins.ai_training import dataset as ds
from bot_mmorpg.plugins.gameplay.adapter import ActionSpec, GameAdapter, Observation
from devtools.play import lessons

PLAN = lessons.LessonPlan(
    "research_sim",
    "reach",
    (1, 2, 3),
    (4, 5),
    {"left": {"move": 0}, "right": {"move": 1}},
    3,
)


class Tiny(GameAdapter):
    game_id = "research_sim"

    def reset(self, seed, challenge):
        self.frame = np.zeros((4, 4, 3), dtype=np.uint8)
        self.n = 0
        self.seed = seed
        return self.observe()

    def observe(self):
        return Observation(self.n, 0, self.frame)

    def step(self, action):
        if action["move"] == -1:
            return
        self.n += 1
        self.frame[:] = self.n

    def allowed_actions(self):
        return [ActionSpec("move", -1, 1, neutral=-1)]

    def status(self):
        return {"success": self.seed != 2, "done": self.n == 2}

    def evaluator_truth(self):
        return {"secret": 99}

    def stop(self):
        self.stopped = True


def teacher(_):
    return lambda obs: {"move": 8 if obs.frame_id else 0}


def test_frame_comes_before_clamped_action_and_one_world_stays_together(
    tmp_path, monkeypatch
):
    from devtools.sim_games import train_from_sim

    report = lessons.collect(PLAN, tmp_path, "demo", Tiny, teacher)
    assert report["ok"] and report["class_counts"] == {"left": 3, "right": 3}
    root = tmp_path / "premium/datasets"
    episodes = ds.load_manifest(root, "demo")["episodes"]
    assert [r["meta"]["success"] for r in episodes] == [True, False, True]
    for e in episodes:
        frames, labels, _ = ds.load_episode(root, "demo", e)
        assert frames[:, 0, 0, 0].tolist() == [0, 1] and labels.tolist() == [0, 1]
        assert e["provenance"] == "teacher_simulator" and "secret" not in str(e)
    with pytest.raises(FileExistsError):
        lessons.collect(PLAN, tmp_path, "demo", Tiny, teacher)
    monkeypatch.setattr(train_from_sim, "train", lambda *a, **kw: (a, kw))
    args, opts = lessons.train(PLAN, tmp_path, "demo")
    assert args == (tmp_path, "demo", "balanced") and opts["compact_batches"]
    with pytest.raises(ValueError, match="incomplete"):
        lessons.train(replace(PLAN, training=(1, 2, 3, 7)), tmp_path, "demo")


@pytest.mark.parametrize(
    "changes",
    [
        dict(training=(1, 2, 4)),
        dict(training=(1, 1, 2)),
        dict(game="online"),
        dict(reserved=()),
        dict(max_steps=0),
    ],
)
def test_bad_plan_cannot_start_a_world(changes, tmp_path):
    with pytest.raises(ValueError):
        lessons.collect(
            replace(PLAN, **changes),
            tmp_path,
            "demo",
            lambda: pytest.fail("started"),
            teacher,
        )


def test_refused_episode_releases_controls_and_is_not_saved(tmp_path):
    ad = Tiny()
    with pytest.raises(ValueError, match="interrupted"):
        lessons.collect(
            PLAN, tmp_path, "demo", lambda: ad, lambda _: lambda obs: {"fire": 1}
        )
    assert ad.stopped and not list(tmp_path.rglob("*.npz"))


def test_student_only_gets_frame_and_local_action_map(monkeypatch, tmp_path):
    from bot_mmorpg.plugins.ai_training import evaluation, export

    man = {
        "label_schema": {"classes": ["left", "right"]},
        "preprocessing": {"input_shape": [4, 4, 3]},
    }
    monkeypatch.setattr(export, "load_bundle", lambda folder: (None, man))
    monkeypatch.setattr(
        evaluation, "model_policy", lambda model: lambda frame: int(frame[0, 0, 0])
    )
    policy = lessons.student(PLAN, tmp_path)
    assert policy(Observation(0, 0, np.ones((4, 4, 3), dtype=np.uint8))) == {"move": 1}
    with pytest.raises(ValueError, match="RGB"):
        policy(Observation(0, 0, np.ones((3, 4, 3), dtype=np.uint8)))
    man["label_schema"]["classes"].reverse()
    with pytest.raises(ValueError, match="class order"):
        lessons.student(PLAN, tmp_path)


def test_context_is_explicit_pre_action_and_ranker_cannot_see_future(tmp_path):
    from devtools.play import ranker

    lessons.collect(
        PLAN,
        tmp_path,
        "demo",
        Tiny,
        teacher,
        context=lambda obs: {"clock": obs.frame_id},
    )
    base = tmp_path / "premium/datasets"
    entries = lessons.checked_episodes(PLAN, tmp_path, "demo")
    assert entries[0]["meta"]["context"] == [{"clock": 0}, {"clock": 1}]

    class Encoder:
        def __init__(self):
            self.seen = []

        def encode(self, image, context):
            tick = context["clock"]
            assert tick == len(self.seen) == image[0, 0, 0]
            return np.array([[1 - tick], [tick]])

        def advance(self, index):
            self.seen.append(index)

    _, report = ranker.train(PLAN, tmp_path, "demo", 2, ["match"], Encoder)
    assert report["train"]["correct"] == 4 and report["diagnostic"]["correct"] == 2
    with pytest.raises(ValueError, match="whole"):
        ranker.train(PLAN, tmp_path, "demo", 3, ["match"], Encoder)
    path = base / "demo" / entries[-1]["file"]
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        ranker.train(PLAN, tmp_path, "demo", 2, ["match"], Encoder)
