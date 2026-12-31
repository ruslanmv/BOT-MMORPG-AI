"""Offline MiniGrid practice only. python -m devtools.minigrid.pilot train|check PATH"""

import argparse
import hashlib
import json
import random
from collections import deque
from pathlib import Path


from bot_mmorpg.plugins.gameplay import action_ranker
from devtools.play import ranker
from . import doorkey as game

LIMIT = 100
TRAIN = range(301, 341)
DEV = range(341, 351)
CHECK = {8: range(401, 441), 16: range(501, 541)}


def script(image):
    """Pick a subgoal and search outwards from the agent, preserving the first move."""
    start, facing, walk, targets = game.observe(image)
    target = next(t for t in targets if t is not None)
    queue = deque([(start, None)])
    seen = {start}
    while queue:
        pos, first = queue.popleft()
        for heading in range(4):
            cell = game.neighbor(pos, heading)
            if cell in seen:
                continue
            seen.add(cell)
            move = heading if first is None else first
            if cell == target:
                if move != facing:
                    return 1 if (move - facing) % 4 == 1 else 0
                if pos == start and target != targets[2]:
                    return 3 if target == targets[0] else 4
                return 2
            if walk[cell]:
                queue.append((cell, move))
    raise ValueError("unreachable script target")


def trial(size, seed, policy, examples=None):
    from minigrid.envs import DoorKeyEnv
    from minigrid.wrappers import FullyObsWrapper

    env = FullyObsWrapper(DoorKeyEnv(size=size))
    try:
        obs, _ = env.reset(seed=seed)
        for step in range(1, LIMIT + 1):
            image = obs["image"]
            x = game.candidates(image) if examples is not None else None
            action = policy(image)
            if examples is not None:
                examples.append((x, action))
            obs, reward, terminated, truncated, _ = env.step(game.CONTROLS[action])
            if terminated or truncated:
                return dict(
                    seed=seed, success=bool(terminated and reward > 0), steps=step
                )
        return dict(seed=seed, success=False, steps=LIMIT)
    finally:
        env.close()


def score(rows):
    return dict(
        wins=sum(r["success"] for r in rows),
        worlds=len(rows),
        mean_capped=sum(r["steps"] if r["success"] else LIMIT for r in rows)
        / len(rows),
    )


def fingerprints(root):
    paths = (
        root / "model.pth",
        Path(__file__),
        Path(game.__file__),
        Path(ranker.__file__),
        Path(action_ranker.__file__),
    )
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def write(path, value):
    with path.open("x") as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")


def train(root):
    root.mkdir(exist_ok=True, parents=True)
    examples = []
    rows = [trial(8, seed, script, examples) for seed in TRAIN]
    x, y = zip(*examples)
    model = ranker.fit(x, y, game.ACTIONS, game.FEATURES)
    write(root / "model.pth", model)
    student = game.Player(json.loads((root / "model.pth").read_text()))
    dev = [trial(8, seed, student.act) for seed in DEV]
    result = dict(
        teacher=score(rows), decisions=len(y), dev=score(dev), hashes=fingerprints(root)
    )
    write(root / "freeze.json", result)
    return result


def check(root):
    freeze = json.loads((root / "freeze.json").read_text())
    if freeze["hashes"] != fingerprints(root):
        raise ValueError("changed model or code")
    student = game.Player(json.loads((root / "model.pth").read_text()))
    with (root / "runs.jsonl").open("x") as f:
        result = {}
        for size, seeds in CHECK.items():
            rows = {"script": [], "student": [], "random": []}
            for seed in seeds:
                rng = random.Random(seed)
                for name, policy in (
                    ("script", script),
                    ("student", student.act),
                    ("random", lambda _: rng.randrange(len(game.ACTIONS))),
                ):
                    row = trial(size, seed, policy)
                    rows[name].append(row)
                    f.write(json.dumps(dict(**row, size=size, player=name)) + "\n")
                    f.flush()
            scores = {name: score(runs) for name, runs in rows.items()}
            wins = scores["student"]["wins"]
            result[size] = dict(
                scores, passed=wins >= 32 and wins >= scores["random"]["wins"] + 8
            )
    write(root / "report.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("train", "check"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps((train if args.stage == "train" else check)(args.root), indent=2))
