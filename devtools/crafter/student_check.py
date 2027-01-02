"""One paired offline practice comparison. See docs/crafter-student-task.md."""

from __future__ import annotations

import argparse
import copy
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

from devtools.crafter import evaluate

SEEDS = {"dev": range(16501, 16505), "compare": range(17501, 17521)}
PLAYERS = ("student", *evaluate.PLAYERS)
FREEZE = Path(__file__).with_name("student_freeze.json")


def hashes(model, teacher):
    # This checks both published perception and the unmodified baseline code.
    original = evaluate.hashes(teacher)
    if original != json.loads(evaluate.FREEZE.read_text()):
        raise ValueError(
            "Use the original Crafter model, evaluator and pinned versions"
        )
    sources = [
        "devtools/crafter/student_check.py",
        "devtools/crafter/student.py",
        "devtools/crafter/lessons.py",
        "devtools/play/lessons.py",
        "devtools/play/ranker.py",
        "src/bot_mmorpg/plugins/gameplay/action_ranker.py",
        "src/bot_mmorpg/plugins/gameplay/crafter_student.py",
    ]
    return {
        "student": evaluate.sha(model),
        "original": original,
        "sources": {name: evaluate.sha(evaluate.ROOT / name) for name in sources},
    }


def check_freeze(stamp):
    if not FREEZE.exists() or stamp != json.loads(FREEZE.read_text()):
        raise ValueError("Student or evaluation inputs differ from the practice freeze")


def student_trial(env, image, seed, checkpoint):
    from bot_mmorpg.plugins.gameplay.crafter_student import Student

    agent = Student(checkpoint)
    wood = 0
    for step in range(1, evaluate.LIMIT + 1):
        move = agent.act(image, {"inventory": {"wood": wood}})
        if type(move) is not int or move not in (1, 2, 3, 4, 5, 8, 11):
            raise ValueError("Unexpected student action")
        image, _, done, info = env.step(move)
        wood = int(info["inventory"]["wood"])
        dead = bool(info["inventory"]["health"] <= 0)
        success = bool(info["achievements"]["make_wood_pickaxe"] and not dead)
        if success or dead or done:
            break
    return dict(seed=seed, player="student", success=success, dead=dead, steps=step)


def run_world(job):
    """Resume completed worlds only when the exact same inputs are still in use."""
    seed, checkpoint, stamp, out = job
    if seed not in SEEDS["dev"] and seed not in SEEDS["compare"]:
        raise ValueError("World outside the practice plan")
    path = out / f"{seed}.json"
    if path.exists():
        saved = json.loads(path.read_text())
        if saved["hashes"] != stamp:
            raise ValueError("Practice inputs changed, refusing to resume")
        return saved["results"]

    import crafter

    env = crafter.Env(seed=seed, size=(64, 64), length=evaluate.LIMIT)
    first = env.reset()
    # Rendering again can advance Crafter's RNG. Clone before any player acts.
    results = {
        "student": student_trial(copy.deepcopy(env), first.copy(), seed, checkpoint)
    }
    for player in evaluate.PLAYERS:
        results[player], _ = evaluate.trial(
            copy.deepcopy(env), first.copy(), seed, player, checkpoint["terrain"]
        )
    evaluate.write(path, {"hashes": stamp, "results": results})
    return results


def score(rows, stage):
    seeds = SEEDS[stage]
    if len(rows) != len(seeds) or any(set(row) != set(PLAYERS) for row in rows):
        raise ValueError("Incomplete paired results")
    scores = {}
    for player in PLAYERS:
        steps = []
        deaths = 0
        for seed, row in zip(seeds, rows):
            trial = row[player]
            if (
                trial["seed"] != seed
                or trial["player"] != player
                or type(trial["steps"]) is not int
                or not 1 <= trial["steps"] <= evaluate.LIMIT
                or type(trial["success"]) is not bool
                or type(trial["dead"]) is not bool
                or (trial["success"] and trial["dead"])
            ):
                raise ValueError("Invalid trial")
            deaths += trial["dead"]
            if trial["success"]:
                steps.append(trial["steps"])
        scores[player] = {
            "successes": len(steps),
            "deaths": deaths,
            "median_success_steps": median(steps) if steps else None,
            "mean_capped_steps": (
                sum(steps) + (len(seeds) - len(steps)) * evaluate.LIMIT
            )
            / len(seeds),
        }
    verdict = "DEV"
    if stage == "compare":
        wins = scores["student"]["successes"]
        best = max(scores[k]["successes"] for k in ("blind", "random"))
        passed = (
            wins >= 16
            and wins >= scores["hybrid"]["successes"] - 2
            and wins >= best + 2
        )
        verdict = "PASS" if passed else "FAIL"
    return dict(stage=stage, seeds=list(seeds), scores=scores, verdict=verdict)


def main():
    from bot_mmorpg.plugins.gameplay.crafter_student import Student

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["dev", "freeze", "compare"])
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--teacher", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    stamp = hashes(args.model, args.teacher)
    checkpoint = json.loads(args.model.read_text())
    if checkpoint["terrain"] != json.loads((args.teacher / "model.pth").read_text()):
        parser.error("The student's terrain classifier must match the teacher's")
    Student(checkpoint)
    if args.stage == "freeze":
        if FREEZE.exists():
            parser.error("Practice freeze already exists")
        evaluate.write(FREEZE, stamp)
        print(f"Commit {FREEZE} before comparing. Student SHA-256 {stamp['student']}")
        return
    if args.stage == "compare":
        check_freeze(stamp)
    args.out.mkdir(exist_ok=True, parents=True)
    summary = args.out / "summary.json"
    if summary.exists():
        parser.error("Completed evaluation already exists")
    jobs = [(s, checkpoint, stamp, args.out) for s in SEEDS[args.stage]]
    with ProcessPoolExecutor(2) as pool:
        rows = list(pool.map(run_world, jobs))
    if hashes(args.model, args.teacher) != stamp:
        raise ValueError("Practice inputs changed during evaluation")
    if args.stage == "compare":
        check_freeze(stamp)
    report = score(rows, args.stage)
    evaluate.write(summary, {**report, "hashes": stamp, "worlds": rows})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
