"""Offline regression controls and read-only Factory + Lab reporting."""

import json

import pytest

from bot_mmorpg.plugins.ai_training.evaluation import SEED_RANGES, rollout_eval
from bot_mmorpg.plugins.platform_bridge.simulator import CourierGrid, oracle_action
from devtools.intelligence_lab.report import experiment_card, export_cards, progress


def game(key, repo=None, rank=1):
    return {
        "game_id": key,
        "priority": rank,
        "platform": "sandbox",
        "rights": {
            "category": "distribution_eligible",
            "model_distribution": "allowed",
        },
        "model": {"repo": repo, "audience": "dev"},
        "release": {"status": "AVAILABLE" if repo else "NONE"},
        "development": {"stage": "QUEUED"},
    }


def test_coverage_counts_variants_once_per_game():
    rows = [
        game("beyond-all-reason", "org/A"),
        game("beyond-all-reason-graphics", "org/a"),
        game("beyond-all-reason", "org/B"),
        game("other", "org/C"),
    ]
    rows[-1]["rights"]["category"] = "research_only"
    data = {"schema": "game-scout.v2", "games": rows}
    report = progress(data)
    assert report["registered_packages"] == 2
    assert report["games_remaining"] == 99
    assert report["minimum_additional_eligible_games"] == 99
    rows.append(game("different", "org/A"))
    with pytest.raises(ValueError, match="Conflicting"):
        progress(data)


def test_shortlist_respects_blockers_and_priority():
    rows = [game("later", rank=3), game("blocked"), game("first", rank=2)]
    rows[1]["development"]["blockers"] = ["missing build"]
    result = progress({"schema": "game-scout.v2", "games": rows})
    assert [r["game_id"] for r in result["review_first"]] == ["first", "later"]


def job():
    return {
        "job_id": "job_1",
        "terminal": True,
        "state": "rejected",
        "plan_hash": "abc",
        "plan": {"seed": 8, "local_path": "private"},
        "artifacts": {},
        "metrics": {},
    }


def test_card_separates_validation_and_test():
    record = job()
    record["metrics"] = {
        "trials": [{"trial": 1, "learning_rate": 0.001, "val": {"macro_f1": 0.8}}],
        "test": {
            "candidate": {"macro_f1": 0.4, "raw": "private"},
            "previous_accepted": None,
        },
        "gate": {"accepted": False},
    }
    card = experiment_card(record)
    assert "private" not in json.dumps(card)
    assert card["validation_trials"][0]["scores"]["macro_f1"] == 0.8
    assert card["held_out"]["candidate"] == {"macro_f1": 0.4}
    assert card["gate_accepted"] is False


def test_rollout_separate_from_frame_scores():
    record = job()
    record["metrics"] = {
        "rounds": [{"round": 0, "val_rollout": {"success_rate": 0.2}}],
        "test": {
            "candidate": {"successes": 0},
            "frame_level_test_split": {"accuracy": 0.9},
        },
    }
    card = experiment_card(record)
    assert card["validation_rollouts"] == [{"success_rate": 0.2}]
    assert card["held_out"]["candidate"]["successes"] == 0
    assert card["held_out"]["frame_level_test_split"]["accuracy"] == 0.9


def test_cards_are_repeatable_and_never_overwrite(tmp_path):
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    out = tmp_path / "cards"
    raw = json.dumps(job())
    source = jobs / "job_1.json"
    source.write_text(raw)
    (jobs / "job_2.json").write_text('{"terminal":false}')
    with pytest.raises(ValueError, match="outside"):
        export_cards(jobs, jobs / "cards")
    assert export_cards(jobs, out) == {"created": 1, "unfinished": 1}
    assert export_cards(jobs, out) == {"unchanged": 1, "unfinished": 1}
    card = next(out.glob("*/experiment_card.json"))
    assert json.loads(card.read_text())["gate_accepted"] is None
    card.write_text("keep")
    with pytest.raises(ValueError, match="Conflicting"):
        export_cards(jobs, out)
    assert card.read_text() == "keep"
    assert source.read_text() == raw


def test_courier_regression_controls():
    """Harness only. Privileged oracle must finish 8/8 and idle must finish 0/8."""
    seeds = list(range(700000, 700008))
    assert all(
        not lo <= seed <= hi for lo, hi in SEED_RANGES.values() for seed in seeds
    )
    assert rollout_eval(lambda _: 4, seeds, CourierGrid)["successes"] == 0
    sim = CourierGrid()
    for seed in seeds:
        sim.reset(seed)
        for _ in range(sim.cfg.max_steps):
            _, _, done, info = sim.step(oracle_action(sim.state()))
            if done:
                break
        assert info["reached_goal"], seed


def test_benchmark_covers_every_published_model():
    """Lab-1 benchmark lists a fresh recording for every model in the Game Library catalog."""
    import importlib.util
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "lab_benchmark", root / "devtools/intelligence_lab/benchmark.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cat = json.loads((root / "docs/games/catalog.json").read_text(encoding="utf-8"))
    games = cat.get("games", cat)
    published = {  # runnable play packages are judged by their closed-loop play test, not this benchmark;
        # bot packages (autoteach-*-bot: scripted bots) by their final-test games, not an image benchmark
        g["repo"].split("/")[1]
        for g in games
        if g.get("repo")
        and g.get("kind") != "runnable"
        and not g["repo"].endswith("-bot")
        and "Bot"
        not in g.get(
            "tags", []
        )  # a bot package with another repo name (e.g. the BAR Tank Commander)
        and "Helper"
        not in g.get(
            "tags", []
        )  # helpers (e.g. the Wesnoth army picker) are pick tables judged by final-test games
    }
    listed = {name for name, _, _ in mod.CHAMPIONS}
    assert published <= listed, sorted(published - listed)


def test_lab2_dedup_is_off_by_default():
    """The Lab-2 near-duplicate filter and the training-seed override never change the default recipe."""
    import inspect
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "devtools" / "sim_games"))
    import train_from_sim as t

    assert inspect.signature(t.build_dataset).parameters["dedup"].default == 0.0
    assert inspect.signature(t.train).parameters["seed"].default is None
    rows = [{"episode": "a", "path": None}, {"episode": "a", "path": None}]
    assert t.dedup_rows(rows, 0) is rows  # threshold 0: nothing read, nothing dropped
