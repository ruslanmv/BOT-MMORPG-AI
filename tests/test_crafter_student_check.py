"""Only synthetic results and tiny test doubles. No Crafter worlds are generated."""

import sys
from types import SimpleNamespace

import pytest

from devtools.crafter import student_check as check


def rows(wins, teacher, blind, random, stage="compare"):
    return [
        {
            p: dict(seed=seed, player=p, steps=10, success=i < count, dead=False)
            for p, count in zip(check.PLAYERS, (wins, teacher, blind, random))
        }
        for i, seed in enumerate(check.SEEDS[stage])
    ]


def test_practice_gates_and_failed_step_cost():
    data = rows(16, 18, 14, 0)
    data[-1]["student"].update(steps=1, dead=True)
    report = check.score(data, "compare")
    assert report["verdict"] == "PASS"
    assert report["scores"]["student"] == {
        "successes": 16,
        "deaths": 1,
        "median_success_steps": 10,
        "mean_capped_steps": (160 + 4 * 300) / 20,
    }
    assert report["scores"]["random"]["median_success_steps"] is None
    for counts in [(15, 15, 1, 0), (16, 19, 1, 0), (18, 18, 1, 17), (18, 18, 17, 1)]:
        assert check.score(rows(*counts), "compare")["verdict"] == "FAIL"
    assert check.score(rows(4, 4, 1, 0, "dev"), "dev")["verdict"] == "DEV"


def test_reject_incomplete_or_impossible_results():
    data = rows(20, 20, 15, 3)
    with pytest.raises(ValueError, match="Incomplete"):
        check.score(data[1:], "compare")
    with pytest.raises(ValueError, match="Invalid"):
        check.score(data[:-1] + [data[0]], "compare")
    data[0]["student"]["dead"] = True
    with pytest.raises(ValueError, match="Invalid"):
        check.score(data, "compare")
    with pytest.raises(ValueError, match="outside"):
        check.run_world((0, {}, {}, None))


def test_freeze_must_exist_and_match(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "FREEZE", tmp_path / "stamp.json")
    with pytest.raises(ValueError, match="freeze"):
        check.check_freeze({"student": "a"})
    check.evaluate.write(check.FREEZE, {"student": "a"})
    check.check_freeze({"student": "a"})
    with pytest.raises(ValueError, match="freeze"):
        check.check_freeze({"student": "b"})


def test_same_start_independent_copies_and_student_only_gets_wood(
    tmp_path, monkeypatch
):
    starts = []

    class Fake:
        def __init__(self, **kwargs):
            self.n = 0

        def reset(self):
            starts.append("reset")
            return [0]

        def step(self, move):
            assert move == 5
            self.n += 1
            return (
                [self.n],
                0,
                self.n == 2,
                {
                    "inventory": {"health": 0 if self.n == 2 else 9, "wood": self.n},
                    "achievements": {"make_wood_pickaxe": self.n == 2},
                },
            )

    class Student:
        def __init__(self, checkpoint):
            pass

        def act(self, image, info):
            assert info == {"inventory": {"wood": image[0]}}
            image[0] += 1
            return 5

    def fake_trial(env, image, seed, player, weights):
        assert image == [0] and env.n == 0
        image[0] = env.n = 7
        starts.append(player)
        return {}, []

    monkeypatch.setitem(sys.modules, "crafter", SimpleNamespace(Env=Fake))
    monkeypatch.setitem(
        sys.modules,
        "bot_mmorpg.plugins.gameplay.crafter_student",
        SimpleNamespace(Student=Student),
    )
    monkeypatch.setattr(check.evaluate, "trial", fake_trial)
    job = (16501, {"terrain": {}}, {"student": "a"}, tmp_path)
    data = check.run_world(job)
    assert data["student"]["dead"] and not data["student"]["success"]
    assert check.run_world(job) == data
    assert starts == ["reset", "hybrid", "blind", "random"]
    with pytest.raises(ValueError, match="resume"):
        check.run_world((16501, {}, {"student": "b"}, tmp_path))
