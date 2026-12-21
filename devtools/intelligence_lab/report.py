"""Read-only Factory + Lab reports. Never schedules, activates or publishes a model."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from devtools.next_games.rights import may_publish

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "devtools/next_games/registry.json"
TARGET = 100

# Multiple capture or runtime routes for one game don't create new games.
ALIASES = {
    "beyond-all-reason-graphics": "beyond-all-reason",
    "starcraft-ii-real-footage": "starcraft-ii",
}


def progress(registry: dict) -> dict:
    """Count registered packages and distinct covered games independently."""
    if registry["schema"] != "game-scout.v2":
        raise ValueError("Expected game-scout.v2")
    eligible = set()
    covered = set()
    repos = {}
    candidates = []
    for game in registry["games"]:
        key = ALIASES.get(game["game_id"], game["game_id"])
        if not may_publish(game["rights"], "model"):
            continue
        eligible.add(key)
        model = game["model"]
        if model["repo"] and game["release"]["status"] in {"AVAILABLE", "PUBLISHED"}:
            repo = model["repo"].casefold()
            identity = (key, model["audience"])
            if repo in repos and repos[repo] != identity:
                raise ValueError(f"Conflicting catalog mapping for {repo}")
            repos[repo] = identity
            covered.add(key)
        elif game["priority"] is not None and game["development"]["stage"] in {
            "INSTALLING",
            "DEVELOPING",
            "QUEUED",
        }:
            candidates.append((game["priority"], key, game))

    # A shortlist for review, never a dispatch list or proof of a supported adapter.
    shortlist = []
    seen = covered.copy()
    for rank, key, game in sorted(candidates, key=lambda row: row[0]):
        if key in seen or game["development"].get("blockers"):
            continue
        seen.add(key)
        shortlist.append(
            {
                "rank": rank,
                "game_id": game["game_id"],
                "platform": game["platform"],
                "stage": game["development"]["stage"],
            }
        )
    return {
        "schema": "factory-coverage.v1",
        "target": TARGET,
        "registered_packages": len(repos),
        "by_audience": dict(Counter(audience for _, audience in repos.values())),
        "games_with_packages": len(covered),
        "packages_remaining": max(0, TARGET - len(repos)),
        "games_remaining": max(0, TARGET - len(covered)),
        "eligible_game_ids_after_known_aliases": len(eligible),
        "minimum_additional_eligible_games": max(0, TARGET - len(eligible)),
        "review_first": shortlist[:5],
    }


def scores(result: dict) -> dict:
    """Keep summary metrics only, never individual predictions or raw logs."""
    fields = (
        "macro_f1",
        "accuracy",
        "success_rate",
        "episodes",
        "successes",
        "mean_steps",
    )
    return {k: result[k] for k in fields if k in result}


def experiment_card(job: dict) -> dict:
    """Project a persisted terminal AutoTeach JobRecord into a local research card."""
    if job.get("terminal") is not True:
        raise ValueError("Job is not terminal")
    plan = job["plan"]
    metrics = job["metrics"]
    artifacts = job["artifacts"]
    report = metrics.get("dataset_report", {})
    test = metrics.get("test", {})
    trials = metrics.get("trials", [])
    rounds = metrics.get("rounds", [])
    return {
        "schema": "experiment-card.v1",
        "pipeline": "autoteach",
        "job_id": job["job_id"],
        "state": job["state"],
        "plan_hash": job["plan_hash"],
        "recipe": {
            k: plan.get(k)
            for k in (
                "game_id",
                "task_id",
                "mode",
                "architecture",
                "seed",
                "dataset_id",
                "epochs",
                "batch_size",
                "learning_rate",
            )
        },
        "model_id": artifacts.get("model_id"),
        "weights_sha256": artifacts.get("weights_sha256"),
        "split_id": artifacts.get("split_id"),
        "dataset_summary": {
            k: report.get(k)
            for k in (
                "dataset_id",
                "episodes",
                "frames",
                "duplicate_frames",
                "class_counts",
            )
        },
        "validation_trials": [
            {
                "trial": t["trial"],
                "learning_rate": t["learning_rate"],
                "scores": scores(t.get("val", {})),
            }
            for t in trials
        ],
        "validation_rollouts": [scores(r["val_rollout"]) for r in rounds],
        "held_out": {
            "metric": test.get("metric"),
            **{
                name: scores(test[name])
                for name in (
                    "candidate",
                    "previous_accepted",
                    "baseline_majority",
                    "baseline_random",
                    "frame_level_test_split",
                )
                if isinstance(test.get(name), dict)
            },
        },
        "gate_accepted": metrics.get("gate", {}).get("accepted"),
    }


def export_cards(jobs: Path, output: Path) -> dict:
    """Keep immutable snapshots outside the runner's directories. Safe to repeat."""
    if not jobs.is_dir():
        raise ValueError("Expected an AutoTeach jobs directory")
    if jobs.resolve() in (output.resolve(), *output.resolve().parents):
        raise ValueError("Keep cards outside the jobs directory")
    counts = Counter()
    for path in sorted(jobs.glob("job_*.json")):
        raw = path.read_bytes()
        job = json.loads(raw)
        if not job.get("terminal"):
            counts["unfinished"] += 1
            continue
        card = experiment_card(job)
        card["source_record_sha256"] = hashlib.sha256(raw).hexdigest()
        # Never construct a filesystem path from job fields.
        dest = output / card["source_record_sha256"] / "experiment_card.json"
        value = json.dumps(card, allow_nan=False, sort_keys=True, indent=2) + "\n"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with dest.open("x", encoding="utf-8") as handle:
                handle.write(value)
        except FileExistsError:
            if dest.read_text(encoding="utf-8") != value:
                raise ValueError(f"Conflicting card at {dest}")
            counts["unchanged"] += 1
        else:
            counts["created"] += 1
    return dict(counts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("progress")
    export = commands.add_parser("cards")
    export.add_argument("jobs", type=Path)
    export.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "progress":
        result = progress(json.loads(REGISTRY.read_text(encoding="utf-8")))
    else:
        result = export_cards(args.jobs, args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
