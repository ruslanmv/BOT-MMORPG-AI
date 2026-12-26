"""Fixed development comparison. Run python -m devtools.mission_compare --out DIR from the repository root."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics

from devtools.mission_bench import LIMITS, TARGET
from bot_mmorpg.plugins.mission import manager, policies, spec
from devtools.mission_pixels import PixelPlanner, bag_count


def run(player, kind, seed):
    counter = bag_count if kind == "farm" else None
    referee = manager.MissionManager(event_counter=counter)
    request = spec.MissionSpec(kind, TARGET[kind], LIMITS, seed=seed)
    data = referee.run(request, player, resume=False).to_dict()
    if counter is None:
        data["reward_verified"] = data["reward_checks"] = None
    data["one_attempt_goal"] = any(
        row["gained"] >= TARGET[kind] for row in data["attempt_log"]
    )
    data["step_violations"] = sum(
        row["steps"] > LIMITS.max_steps for row in data["attempt_log"]
    )
    return data


def summarize(rows):
    n = len(rows)
    successes = sum(r["completed"] for r in rows)
    checks = sum(r["reward_checks"] or 0 for r in rows)
    correct = sum(r["reward_verified"] or 0 for r in rows)
    return {
        "completed": successes,
        "runs": n,
        "one_attempt_goal": sum(r["one_attempt_goal"] for r in rows),
        "first_try": sum(r["completed"] and r["attempts"] == 1 for r in rows),
        "mean_steps_all_runs": round(statistics.mean(r["steps"] for r in rows), 2),
        "automatic_recoveries": sum(r["interventions"] for r in rows),
        "action_attempt_step_violations": sum(
            r["budget_violations"] + r["step_violations"] for r in rows
        ),
        "independent_bag_matches": [correct, checks] if checks else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    directory = parser.parse_args().out
    directory.mkdir(parents=True, exist_ok=False)
    stats, all_rows = {}, {}
    players = [
        policies.RandomPlayer(0),
        policies.Teacher(),
        PixelPlanner(False),
        PixelPlanner(),
    ]
    with (directory / "attempts.jsonl").open("w") as log:
        for pl in players:
            stats[pl.name] = {}
            kinds = ("farm",) if pl.name == "probe_after_move" else spec.KINDS
            for kind in kinds:
                rows = [run(pl, kind, i) for i in range(2900, 2960)]
                for row in rows:
                    log.write(json.dumps(row) + "\n")
                stats[pl.name][kind] = summarize(rows)
                all_rows[pl.name, kind] = rows
    for kind in spec.KINDS:
        item = stats["pixel_planner"][kind]
        item["passes_development_rule"] = (
            item["completed"] >= 36
            and item["completed"] - stats["random"][kind]["completed"] >= 18
            and not item["action_attempt_step_violations"]
        )
    pairs = [
        (r["steps"], s["steps"])
        for r, s in zip(
            all_rows["probe_after_move", "farm"], all_rows["pixel_planner", "farm"]
        )
        if r["completed"] and s["completed"]
    ]
    result = {
        "protocol": "docs/visual-control.md",
        "policy_sha256": hashlib.sha256(
            Path(__file__).with_name("mission_pixels.py").read_bytes()
        ).hexdigest(),
        "seeds": [2900, 2959],
        "limits": vars(LIMITS),
        "targets": TARGET,
        "results": stats,
        "paired_farm_successes": len(pairs),
        "paired_total_steps_probe_then_memory": [
            sum(x for x, _ in pairs),
            sum(y for _, y in pairs),
        ],
    }
    (directory / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not all(
        item["passes_development_rule"] for item in stats["pixel_planner"].values()
    ):
        raise SystemExit("The planner missed the development rule")


if __name__ == "__main__":
    main()
