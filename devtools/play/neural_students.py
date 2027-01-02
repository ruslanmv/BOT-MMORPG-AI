"""Offline developer tools. No game import or label collection at runtime."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import random
from importlib.metadata import version
from pathlib import Path

import numpy as np

from bot_mmorpg.plugins.gameplay import crafter_observation, neural_player
from devtools.crafter import evaluate, lessons
from devtools.minigrid import pilot
from devtools.play import neural_fit
from devtools.play.lessons import checked_episodes
from bot_mmorpg.plugins.ai_training import dataset as ds

ROOT = evaluate.ROOT
PLAN = ROOT / "docs/neural-students-task.md"
PIN = Path(__file__).with_name("neural_freeze.json")
GAMES = ("crafter", "minigrid")
CHECK = {
    "crafter": {"pickaxe": range(19501, 19521)},
    "minigrid": {"8": range(701, 741), "16": range(801, 841)},
}
DEV = {"crafter": {"pickaxe": range(16501, 16505)}, "minigrid": {"8": range(341, 351)}}
sha = evaluate.sha


def read(file):
    return json.loads(file.read_text(encoding="utf-8"))


def write_once(file, data):
    with file.open("x", encoding="utf-8") as f:
        json.dump(data, f, sort_keys=True, allow_nan=False, indent=1)
        f.write("\n")


def crafter_examples(root, terrain):
    """Use complete episodes, preserve recording order and pre-action context."""
    plan = lessons.PLAN
    dataset = lessons.CONTEXT_DATASET
    obs = crafter_observation
    if tuple(plan.actions) != obs.ACTIONS or tuple(plan.actions.values()) != tuple(
        {"move": c} for c in obs.CODES
    ):
        raise ValueError("Crafter action mismatch")
    entries = checked_episodes(plan, root, dataset)
    if [r["meta"]["seed"] for r in entries] != list(range(12501, 12533)):
        raise ValueError("unexpected training worlds")
    splits = ([], [])
    for i, entry in enumerate(entries):
        x, y, mask = ds.load_episode(
            root / "premium/datasets", dataset, entry, verify_hash=True
        )
        contexts = entry["meta"]["context"]
        if (
            len(x) != len(y)
            or len(y) != entry["frames"]
            or len(contexts) != len(y)
            or not 0 < len(y) <= plan.max_steps
            or y.shape != (len(y),)
            or y.dtype.kind not in "iu"
            or np.any(y < 0)
            or np.any(y >= len(obs.ACTIONS))
            or mask.shape != y.shape
            or mask.dtype.kind != "b"
            or not mask.all()
        ):
            raise ValueError("incomplete Crafter examples")
        enc = obs.Encoder(terrain)
        for frame, ctx, label in zip(x, contexts, y):
            splits[int(i >= 24)].append((enc.encode(frame, ctx), int(label)))
            enc.advance(int(label))
    return splits


def minigrid_examples():
    from bot_mmorpg.plugins.gameplay import doorkey_observation as obs

    if (obs.ACTIONS, obs.CONTROLS, obs.FEATURES) != (
        pilot.game.ACTIONS,
        pilot.game.CONTROLS,
        pilot.game.FEATURES,
    ):
        raise ValueError("MiniGrid teacher and player action layouts differ")
    examples = []

    def demonstrate(image):
        row = obs.candidates(image)
        answer = pilot.script(image)
        examples.append((row, answer))
        return answer

    for seed in pilot.TRAIN:
        pilot.trial(8, seed, demonstrate)
    return examples, []


def training_stats(model, examples):
    y = [label for _, label in examples]
    chosen = [model.predict(row) for row, _ in examples]
    return {
        "decisions": len(y),
        "correct": sum(a == b for a, b in zip(y, chosen)),
        "actions_predicted": sorted(set(chosen)),
    }


def train(game, out, approved_plan, data=None, teacher=None):
    if not approved_plan or approved_plan != sha(PLAN):
        raise ValueError("approve the exact current plan before training")
    if PIN.exists() and game in read(PIN):
        raise ValueError("this pilot is frozen, use a new reviewed plan and worlds")
    checkpoint = {"schema": "neural-player.v1", "game": game}
    actions, features = neural_player.specs(game)
    if out.exists():
        raise FileExistsError(out)
    if game == "crafter":
        if (
            data is None
            or teacher is None
            or evaluate.hashes(teacher) != read(evaluate.FREEZE)
        ):
            raise ValueError("expected recordings and original terrain checkpoint")
        checkpoint["terrain"] = read(teacher / "model.pth")
        examples, diagnostic = crafter_examples(data, checkpoint["terrain"])
    else:
        examples, diagnostic = minigrid_examples()
    x, y = zip(*examples)
    checkpoint["network"] = neural_fit.fit(x, y, actions, features)
    out.mkdir(parents=True, exist_ok=False)
    weights = out / "student.json"
    write_once(weights, checkpoint)
    saved = neural_player.Player(game, read(weights))
    report = {
        "game": game,
        "plan_sha256": approved_plan,
        "weights_sha256": sha(weights),
        "train": training_stats(saved.model, examples),
        "examples_sha256": hashlib.sha256(
            np.asarray(x, dtype="<f8").tobytes() + np.asarray(y, dtype="<i4").tobytes()
        ).hexdigest(),
    }
    if diagnostic:
        report["diagnostic"] = training_stats(saved.model, diagnostic)
    write_once(out / "training.json", report)
    return report


def fingerprints(game, out):
    base = "src/bot_mmorpg/plugins/gameplay/"
    files = [
        "devtools/play/neural_students.py",
        "devtools/play/neural_fit.py",
        "devtools/play/lessons.py",
        base + "neural_player.py",
        base + "neural_ranker.py",
    ]
    packages = ["numpy"]
    if game == "crafter":
        files.extend(
            [
                base + "crafter_observation.py",
                base + "crafter_policy.py",
                "devtools/crafter/evaluate.py",
                "devtools/crafter/lessons.py",
                "src/bot_mmorpg/plugins/ai_training/dataset.py",
            ]
        )
        packages += ["crafter", "pillow", "opensimplex"]
    else:
        files.extend(
            [
                base + "doorkey_observation.py",
                "devtools/minigrid/pilot.py",
                "devtools/minigrid/doorkey.py",
            ]
        )
        packages += ["gymnasium", "minigrid"]
    model = out / "student.json"
    neural_player.Player(game, read(model))
    training = read(out / "training.json")
    stats = training["train"]
    if (
        training["game"] != game
        or training["weights_sha256"] != sha(model)
        or training["plan_sha256"] != sha(PLAN)
        or not 0 < stats["correct"] <= stats["decisions"]
        or stats["correct"] < 0.95 * stats["decisions"]
        or stats["actions_predicted"] != list(range(len(neural_player.specs(game)[0])))
    ):
        raise ValueError("model, plan or training checks failed")
    return {
        "sources": {name: sha(ROOT / name) for name in files},
        "versions": {k: version(k) for k in packages},
        "weights_sha256": sha(model),
        "plan_sha256": sha(PLAN),
        "training_sha256": sha(out / "training.json"),
    }


def crafter_world(model, seed, paired):
    import crafter

    env = crafter.Env(seed=seed, size=(64, 64), length=evaluate.LIMIT)
    try:
        first = env.reset()
        student = neural_player.Player("crafter", model)
        trial = copy.deepcopy(env)
        image = first.copy()
        wood = 0
        for step in range(1, evaluate.LIMIT + 1):
            action = student.act(image, {"inventory": {"wood": wood}})
            image, _, done, info = trial.step(action)
            wood = int(info["inventory"]["wood"])
            dead = bool(info["inventory"]["health"] <= 0)
            success = bool(info["achievements"]["make_wood_pickaxe"] and not dead)
            if success or dead or done:
                break
        row = {
            "student": dict(
                seed=seed, player="student", steps=step, success=success, dead=dead
            )
        }
        if paired:
            for role in evaluate.PLAYERS:
                row[role], _ = evaluate.trial(
                    copy.deepcopy(env), first.copy(), seed, role, model["terrain"]
                )
        return row
    finally:
        if hasattr(env, "close"):
            env.close()


def door_world(model, seed, size, paired):
    agent = neural_player.Player("minigrid", model)
    row = {"student": pilot.trial(size, seed, agent.act)}
    if paired:
        rng = random.Random(seed)
        row["teacher"] = pilot.trial(size, seed, pilot.script)
        row["random"] = pilot.trial(size, seed, lambda _: rng.randrange(5))
    return row


def summarize(game, rows, paired):
    """Reject missing, substituted, repeated or out-of-budget results."""
    crafter = game == "crafter"
    limit = 300 if crafter else 100
    roles = ["student"]
    if paired:
        roles += list(evaluate.PLAYERS) if crafter else ["teacher", "random"]
    groups = (CHECK if paired else DEV)[game]
    if set(groups) != set(rows):
        raise ValueError("wrong world groups")
    scores = {}
    passed = True
    for group, seeds in groups.items():
        trials = rows[group]
        if len(trials) != len(seeds) or any(set(row) != set(roles) for row in trials):
            raise ValueError("incomplete comparison")
        result = {}
        for role in roles:
            length = wins = deaths = 0
            for seed, row in zip(seeds, trials):
                r = row[role]
                if (
                    r["seed"] != seed
                    or type(r["steps"]) is not int
                    or not 1 <= r["steps"] <= limit
                    or type(r["success"]) is not bool
                    or (
                        crafter
                        and (
                            r["player"] != role
                            or type(r["dead"]) is not bool
                            or (r["dead"] and r["success"])
                        )
                    )
                ):
                    raise ValueError("bad trial, seed or role")
                wins += r["success"]
                length += r["steps"] if r["success"] else limit
                if crafter:
                    deaths += r["dead"]
            score = {
                "worlds": len(seeds),
                "wins": wins,
                "mean_capped_steps": length / len(seeds),
            }
            if crafter:
                score["deaths"] = deaths
            result[role] = score
        scores[group] = result
        if paired:
            n = result["student"]["wins"]
            if crafter:
                passed &= (
                    n >= 16
                    and n >= result["hybrid"]["wins"] - 2
                    and n >= max(result[r]["wins"] for r in ("blind", "random")) + 2
                )
            else:
                passed &= n >= 32 and n >= result["random"]["wins"] + 8
    return {
        "scores": scores,
        "verdict": ("PASS" if passed else "FAIL") if paired else "DEV",
    }


def evaluate_saved(game, out, paired):
    stamp = fingerprints(game, out)
    if paired and (
        not PIN.exists()
        or stamp != read(PIN).get(game)
        or not (out / "freeze.json").is_file()
        or read(out / "freeze.json") != stamp
    ):
        raise ValueError("freeze the exact model and sources first")
    checkpoint = read(out / "student.json")
    groups = (CHECK if paired else DEV)[game]
    rows = {name: [] for name in groups}
    log = out / ("trials.jsonl" if paired else "dev.jsonl")
    result_path = out / ("report.json" if paired else "development.json")
    if result_path.exists():
        raise FileExistsError("already evaluated, verify the existing evidence instead")
    schedule = [(name, seed) for name, seeds in groups.items() for seed in seeds]
    # Keep complete pairs across interruptions, and reject partial, reordered or
    # foreign logs before starting another world.
    if log.exists():
        raw = log.read_bytes()
        if raw and not raw.endswith(b"\n"):
            raise ValueError("interrupted trial row, review before proceeding")
        saved = raw.splitlines()
        if len(saved) > len(schedule):
            raise ValueError("too many prior trials")
        for (name, seed), line in zip(schedule, saved):
            previous = json.loads(line)
            if (
                previous["group"] != name
                or previous["weights_sha256"] != stamp["weights_sha256"]
                or previous["results"]["student"]["seed"] != seed
                or previous["plan_sha256"] != stamp["plan_sha256"]
            ):
                raise ValueError("existing trials belong to a different experiment")
            rows[name].append(previous["results"])
        schedule = schedule[len(saved) :]
    with log.open("a", encoding="utf-8", newline="\n") as f:
        for name, seed in schedule:
            row = (
                crafter_world(checkpoint, seed, paired)
                if game == "crafter"
                else door_world(checkpoint, seed, int(name), paired)
            )
            f.write(
                json.dumps(
                    {
                        "group": name,
                        "results": row,
                        "weights_sha256": stamp["weights_sha256"],
                        "plan_sha256": stamp["plan_sha256"],
                    },
                    sort_keys=True,
                )
                + "\n"
            )
            f.flush()
            rows[name].append(row)
            print(game, name, seed, row["student"]["success"], flush=True)
    if fingerprints(game, out) != stamp:
        raise ValueError("model or source changed during evaluation")
    report = {
        "game": game,
        "weights_sha256": stamp["weights_sha256"],
        "trials_sha256": sha(log),
        **summarize(game, rows, paired),
    }
    write_once(result_path, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["train", "dev", "freeze", "check"])
    parser.add_argument("game", choices=GAMES)
    parser.add_argument("out", type=Path)
    parser.add_argument("--approved-plan")
    parser.add_argument("--data", type=Path)
    parser.add_argument("--teacher", type=Path)
    args = parser.parse_args()
    if args.command == "train":
        result = train(args.game, args.out, args.approved_plan, args.data, args.teacher)
    elif args.command == "freeze":
        result = fingerprints(args.game, args.out)
        write_once(args.out / "freeze.json", result)
    else:
        result = evaluate_saved(args.game, args.out, args.command == "check")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
