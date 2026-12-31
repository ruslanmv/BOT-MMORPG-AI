"""Factory coverage for teaching from all choices and measuring each control."""

import pytest

from bot_mmorpg.plugins.gameplay import foobillard_multi_shots as game
from bot_mmorpg.plugins.gameplay.neural_ranker import NeuralRanker
from devtools.foobillard_multi import pilot
from devtools.game_factory import cli
from devtools.play import shot_outcomes


def test_outcome_fit_uses_all_attempts_and_exports_standard_ranker():
    options = ("left", "right", "up")
    features = ("value", "constant")
    x = [[[i, 1.0] for i in row] for row in ((0, 1, 2), (1, 0, 1), (-1, 0, -1))]
    checkpoint = shot_outcomes.fit(
        x, [[0, 1, 1], [1, 0, 1], [0, 0, 0]], options, features
    )
    net = NeuralRanker(checkpoint, actions=options, features=features)
    assert net.predict([[1, 1], [0, 1], [-1, 1]]) == 0
    assert net.predict([[0, 1], [-1, 1], [1, 1]]) == 2
    for invalid in ([[0, 0, 0]] * 3, [[1, 2, 0]] * 3, [[1, 0]] * 3, [0, 1, 0]):
        with pytest.raises(ValueError):
            shot_outcomes.fit(x, invalid, options, features)


def test_pilot_can_train_without_touching_either_real_split(tmp_path, monkeypatch):
    folder = tmp_path / "app"
    engine = tmp_path / "engine"
    engine.write_bytes(b"fixture")
    f = cli.Factory(pilot, tmp_path, folder)
    assert f.identity()["rights"] == "research_only"
    assert f.preview.name == "foobillard_multi"
    assert f.pins != cli.Factory(cli.pilot, tmp_path, folder).pins
    monkeypatch.setattr(pilot, "engine", lambda: engine)
    monkeypatch.setattr(pilot, "COUNTS", dict(teach=4, check=2, final=2))
    table = game.layout("practice", 1)
    monkeypatch.setattr(pilot, "_tables", lambda split: [table] * pilot.COUNTS[split])

    def attempts(tables):
        for i, _ in enumerate(tables):
            yield [
                game.Result(
                    1, (-1, 0 if i % 2 == 0 and a in (0, 1) else -1, -1, -1, -1), (), a
                )
                for a in range(36)
            ]

    monkeypatch.setattr(pilot, "_attempts", attempts)
    with pytest.raises(ValueError, match="Teacher failed"):
        pilot.validate()
    monkeypatch.setattr(pilot, "validate", lambda: {"teacher_wins": 2})

    def compare(student, split):
        assert split == "check"
        NeuralRanker(student, actions=game.ACTIONS, features=game.FEATURES)
        return {"fixture": True}, []

    monkeypatch.setattr(pilot, "benchmark", compare)
    monkeypatch.setattr(pilot, "passed", lambda s, n: s["fixture"])
    f.run("register")
    f.run("validate")
    assert f.run("teach") == dict(examples=4, teacher_wins=2)
    lessons = cli.require(f.work / "lessons.json")
    assert sum(lessons[0][1]) == 2 and sum(lessons[1][1]) == 0
    assert f.run("train")["weights_sha256"] == cli.sha(f.work / "student.json")


def test_fixed_power_is_a_paired_ablation(monkeypatch):
    tables = [game.layout("practice", i) for i in range(4)]
    monkeypatch.setattr(pilot, "_tables", lambda split: tables)
    choices = iter([0, 5, 21, 34])

    class Ranker:
        def __init__(self, *args, **kwargs):
            pass

        def predict(self, rows):
            return next(choices)

    monkeypatch.setattr(pilot, "NeuralRanker", Ranker)

    def score(batch):
        results = []
        for table, a in batch:
            target, pocket, _ = game.decode(a)
            pockets = [-1] * 5
            if a in (0, 4, 34):
                pockets[target] = pocket
            results.append(game.Result(target, tuple(pockets), (), a))
        return results

    monkeypatch.setattr(game, "shoot", score)
    scores, trace = pilot.benchmark({}, "check")
    assert [t["fixed_medium"][0] for t in trace] == [1, 4, 22, 34]
    assert (
        scores["fixed_medium"]["student_only"]
        == scores["fixed_medium"]["baseline_only"]
        == 1
    )
    assert scores["student"]["powers"] == [2, 1, 1]
    assert scores["student"]["targets"] == [2, 2]
    assert scores["teacher"]["wins"] == 4


@pytest.mark.parametrize(
    "player,key,change",
    [
        ("student", "wins", 139),
        ("student", "blocked_wins", 54),
        ("student", "scratches", 21),
        ("student", "powers", [181, 19, 0]),
        ("student", "targets", [0, 200]),
        ("random", "wins", 91),
        ("smallest_cut", "wins", 121),
    ],
)
def test_multi_gates_are_independent(player, key, change):
    scores = dict(
        student=dict(
            wins=140,
            blocked_wins=55,
            scratches=20,
            powers=[180, 20, 0],
            targets=[100, 100],
        ),
        random=dict(wins=90),
        smallest_cut=dict(wins=120),
    )
    assert pilot.passed(scores, 200)
    scores[player][key] = change
    assert not pilot.passed(scores, 200)
