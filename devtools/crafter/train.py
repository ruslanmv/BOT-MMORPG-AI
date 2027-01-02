"""Collect local tile labels on training worlds and fit a class-balanced ridge model."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np

from bot_mmorpg.plugins.gameplay.crafter_policy import (
    CLASSES,
    FEATURES,
    SCHEMA,
    Policy,
    features,
)

TRAIN = range(12501, 12533)


def examples(seed):
    import crafter

    env = crafter.Env(seed=seed, length=300, size=(64, 64))
    obs = env.reset()
    rng = random.Random(seed)
    move = 1
    for step in range(90):
        if step % 3 == 0:
            x, y = env._player.pos  # Teacher only, never passed to Policy.
            labels = []
            for j in range(y - 3, y + 4):
                for i in range(x - 4, x + 5):
                    material, obj = env._world[i, j]
                    if obj is not None:
                        labels.append(0)
                    elif material == "tree":
                        labels.append(2)
                    else:
                        labels.append(int(material in ("grass", "sand", "path")))
            yield features(obs), np.array(labels)
        if rng.random() < 0.35:
            move = rng.randint(1, 4)
        obs, _, done, _ = env.step(move)
        if done:
            break


def fit(batches):
    # Sufficient statistics only. Neither images nor patches are saved.
    normal = np.zeros((3, FEATURES, FEATURES))
    totals = np.zeros((3, FEATURES))
    counts = np.zeros(3, dtype=np.int64)
    for x, y in batches:
        for i in range(3):
            block = x[y == i]
            normal[i] += block.T @ block
            totals[i] += block.sum(axis=0)
            counts[i] += len(block)
    if counts.min() < 40:
        raise ValueError("Fewer than 40 training examples for a terrain class")
    gram = (normal / counts[:, None, None]).sum(axis=0)
    rhs = (totals / counts[:, None]).T
    coef = np.linalg.solve(gram + np.eye(FEATURES) * 1e-5, rhs)
    weights = {"schema": SCHEMA, "classes": list(CLASSES), "coef": coef.tolist()}
    Policy(weights)
    return weights, dict(zip(CLASSES, counts.tolist()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    if (args.out / "model.pth").exists():
        parser.error("Choose a fresh training directory")
    weights, counts = fit(batch for seed in TRAIN for batch in examples(seed))
    for name, data in [
        ("model.pth", weights),
        ("training.json", {"counts": counts, "seeds": list(TRAIN)}),
    ]:
        (args.out / name).write_text(
            json.dumps(data, sort_keys=True, allow_nan=False) + "\n"
        )
    print(counts)


if __name__ == "__main__":
    main()
