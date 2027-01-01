"""No rooms are opened in gate tests."""

import pytest

pytest.importorskip("torch")
from devtools import mission_experts_check as trial  # noqa: E402


def reports():
    def row(kind, i, done):
        return dict(
            mission=kind,
            seed=i,
            completed=done,
            reward_checks=None,
            reward_verified=None,
            one_attempt_goal=done,
            attempts=1,
            steps=80,
            interventions=0,
            budget_violations=0,
            step_violations=0,
            attempt_log=[{"end": "done" if done else "steps"}],
            status="done" if done else "out_of_attempts",
        )

    def player(count):
        return {
            k: [row(k, s, i < count) for i, s in enumerate(trial.CHECK)]
            for k in trial.KINDS
        }

    rows = {"archived": player(35), "random": player(18), "ablation": player(2)}
    for seed in trial.SEEDS:
        rows[f"experts-{seed}"] = player(36)
        rows[f"single-{seed}"] = player(33)
        rows[f"unmasked-{seed}"] = player(38)
    return rows


def test_a_tie_or_single_miss_is_no_pass():
    data = reports()
    checks = {"auc_pass": True, "timing_pass": True}
    result = trial.score(data, checks)
    assert result["passed"]
    assert result["gates"]["experts-17"]["vs_unmasked"]["farm"] == {
        "gained": 0,
        "lost": 2,
    }
    timed_out = reports()
    timed_out["experts-17"]["travel"][-1]["status"] = "time_budget"
    assert not trial.score(timed_out, checks)["passed"]
    assert not trial.score(data, dict(checks, auc_pass=False))["passed"]
    assert not trial.score(data, dict(checks, timing_pass=False))["passed"]
    data["single-29"] = data["experts-29"]
    assert not trial.score(data, checks)["passed"]
    for name, i in [("experts-17", 35), ("random", 18)]:
        data = reports()
        data[name]["fight"][i]["completed"] ^= True
        assert not trial.score(data, checks)["passed"]
    data = reports()
    data["experts-43"]["travel"][0]["step_violations"] = 1
    assert not trial.score(data, checks)["passed"]
    data["experts-43"]["travel"].pop()
    with pytest.raises(ValueError, match="Missing"):
        trial.score(data, checks)


def test_ablation_and_order_check():
    a, b = trial.RandomScores(), trial.RandomScores()
    for agent in (a, b):
        agent.reset("fight")
    assert [a.act(None) for _ in range(50)] == [b.act(None) for _ in range(50)]
    rows = reports()["random"]["farm"]
    with pytest.raises(ValueError, match="Unpaired"):
        trial.paired(rows, rows[::-1])
