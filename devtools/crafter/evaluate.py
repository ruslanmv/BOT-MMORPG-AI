"""Paired closed-loop Crafter evaluation. Final trials require a committed freeze."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import random
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from statistics import median

from bot_mmorpg.plugins.gameplay import crafter_policy
from bot_mmorpg.plugins.gameplay.crafter_policy import LIMIT, Policy, recipe

PLAYERS = ("hybrid", "blind", "random")
SEEDS = {"validation": range(13501, 13521), "final": range(14501, 14541)}
ROOT = Path(__file__).resolve().parents[2]
FREEZE = Path(__file__).with_name("freeze.json")
RULE = "At least 32/40 alive with a wooden pickaxe within 300 actions, and >=4 more successes than the stronger baseline."


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hashes(model):
    return {
        "weights": sha(model / "model.pth"),
        "controller": sha(Path(crafter_policy.__file__)),
        "evaluator": sha(Path(__file__)),
        "trainer": sha(Path(__file__).with_name("train.py")),
        "crafter": version("crafter"),
        "numpy": version("numpy"),
        "pillow": version("pillow"),
        "opensimplex": version("opensimplex"),
    }


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True, indent=1, allow_nan=False) + "\n")
    tmp.replace(path)


class Blind:
    """Gather and craft with inventory feedback but no visual input."""

    def __init__(self, rng):
        self.rng = rng
        self.last = self.wood = 0
        self.move = rng.randint(1, 4)

    def act(self, wood):
        action = recipe(wood, self.wood, self.last)
        if action is None:
            if 1 <= self.last <= 4:
                action = 5
            else:
                if self.rng.random() >= 0.7:
                    self.move = (self.move - 1 + self.rng.randint(1, 3)) % 4 + 1
                action = self.move
        self.last, self.wood = action, wood
        return action


def trial(env, obs, seed, player, weights, capture=None):
    rng = random.Random(seed)
    agent = Policy(weights) if player == "hybrid" else Blind(rng)
    inventory = {}
    events = []
    if capture:
        capture(obs, 0)
    for step in range(1, LIMIT + 1):
        if player == "hybrid":
            action = agent.act(obs, {"inventory": inventory})
        elif player == "blind":
            action = agent.act(inventory.get("wood", 0))
        else:
            action = rng.randrange(17)
        obs, reward, done, info = env.step(action)
        inventory = info["inventory"]
        dead = bool(inventory["health"] <= 0)
        success = bool(info["achievements"]["make_wood_pickaxe"] and not dead)
        if player == "hybrid":
            events.append(
                dict(
                    schema="play-events.v1",
                    kind="decision",
                    step=step - 1,
                    frame=step - 1,
                    action={"move": int(action)},
                    name=env.action_names[action],
                    reward=float(reward),
                    wood_after=int(inventory["wood"]),
                    health_after=int(inventory["health"]),
                )
            )
        if capture:
            capture(obs, step)
        if success or done or dead:
            break
    result = dict(seed=seed, player=player, success=success, dead=dead, steps=step)
    if player == "hybrid":
        events.append({"schema": "play-events.v1", "kind": "result", **result})
    return result, events


def run_world(job):
    import crafter

    seed, weights, stamp, out = job
    path = out / f"{seed}.json"
    logs = out / f"play-events-{seed}.jsonl"
    if path.exists():
        saved = json.loads(path.read_text())
        if saved["hashes"] != stamp or saved["log_sha256"] != sha(logs):
            raise ValueError("Evidence changed, refusing to resume")
        return saved["results"]
    # Generate the initial state once and give each player an independent
    # copy, including the game's RNG. Rendering twice can change its RNG.
    env = crafter.Env(seed=seed, size=(64, 64), length=LIMIT)
    first = env.reset()
    results = {}
    for player in PLAYERS:
        result, events = trial(copy.deepcopy(env), first.copy(), seed, player, weights)
        results[player] = result
        if events:
            logs.write_text("".join(json.dumps(x) + "\n" for x in events))
    write(path, dict(results=results, hashes=stamp, log_sha256=sha(logs)))
    return results


def score(rows, stage):
    seeds = list(SEEDS[stage])
    if len(rows) != len(seeds):
        raise ValueError("Incomplete world set")
    summary = {}
    for player in PLAYERS:
        results = [row[player] for row in rows]
        for seed, r in zip(seeds, results):
            if (
                r["seed"] != seed
                or r["player"] != player
                or not 1 <= r["steps"] <= LIMIT
                or type(r["success"]) is not bool
                or type(r["dead"]) is not bool
                or (r["success"] and r["dead"])
            ):
                raise ValueError("Invalid trial")
        steps = [r["steps"] for r in results if r["success"]]
        summary[player] = dict(
            successes=len(steps),
            deaths=sum(r["dead"] for r in results),
            median_success_steps=median(steps) if steps else None,
            mean_capped_steps=(sum(steps) + (len(seeds) - len(steps)) * LIMIT)
            / len(seeds),
        )
    best = max(summary[k]["successes"] for k in ("blind", "random"))
    target, margin = (32, 4) if stage == "final" else (16, 2)
    won = summary["hybrid"]["successes"]
    return {
        "stage": stage,
        "seeds": seeds,
        "scores": summary,
        "verdict": "PASS" if won >= target and won - best >= margin else "FAIL",
    }


def load_evidence(out, stage, stamp):
    rows = []
    for seed in SEEDS[stage]:
        doc = json.loads((out / f"{seed}.json").read_text())
        log = out / f"play-events-{seed}.jsonl"
        if doc["hashes"] != stamp or doc["log_sha256"] != sha(log):
            raise ValueError("Evidence does not match the freeze")
        events = [json.loads(line) for line in log.read_text().splitlines()]
        expected = doc["results"]["hybrid"]
        if (
            len(events) != expected["steps"] + 1
            or events[-1] != {"schema": "play-events.v1", "kind": "result", **expected}
            or any(
                e["step"] != i or e["kind"] != "decision"
                for i, e in enumerate(events[:-1])
            )
        ):
            raise ValueError("Invalid event log")
        rows.append(doc["results"])
    return rows, score(rows, stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=SEEDS)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--jobs", default=2, type=int, choices=[1, 2])
    args = parser.parse_args()
    model = args.root / "model"
    stamp = hashes(model)
    if stamp["crafter"] != "1.8.3":
        parser.error("Use crafter 1.8.3")
    if args.stage == "final":
        if json.loads(FREEZE.read_text()) != stamp:
            parser.error("Frozen files differ")
        _, validation = load_evidence(args.root / "validation", "validation", stamp)
        if validation["verdict"] != "PASS":
            parser.error("Validation did not pass")
    out = args.root / args.stage
    out.mkdir(exist_ok=True, parents=True)
    if (out / "summary.json").exists():
        parser.error("Completed evaluation already exists")
    weights = json.loads((model / "model.pth").read_text())
    Policy(weights)
    jobs = [(seed, weights, stamp, out) for seed in SEEDS[args.stage]]
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(run_world, jobs):
            print(
                row["hybrid"]["seed"],
                {p: r["steps"] if r["success"] else "-" for p, r in row.items()},
                flush=True,
            )
    if hashes(model) != stamp:
        raise ValueError("Frozen inputs changed during evaluation")
    _, summary = load_evidence(out, args.stage, stamp)
    write(out / "summary.json", {**summary, "hashes": stamp})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
