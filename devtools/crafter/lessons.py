"""Small action imitation experiment, separate from the published hybrid player."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from bot_mmorpg.plugins.gameplay.games import crafter
from devtools.crafter.evaluate import SEEDS
from devtools.crafter.train import TRAIN
from devtools.play import lessons

PLAN = lessons.LessonPlan(
    "crafter",
    crafter.GOAL,
    tuple(TRAIN),
    tuple(SEEDS["validation"]) + tuple(SEEDS["final"]) + (15501, 15502),
    {
        name: {"move": code}
        for code, name in [
            (1, "left"),
            (2, "right"),
            (3, "up"),
            (4, "down"),
            (5, "gather"),
            (8, "place_table"),
            (11, "craft_pickaxe"),
        ]
    },
    crafter.MAX_STEPS,
)


CONTEXT_DATASET = "crafter-actions-v2"


def wood(obs):
    return {"wood": int(obs.info.get("inventory", {}).get("wood", 0))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["collect", "collect-context", "train"])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--teacher", type=Path, help="Local verified Crafter bundle")
    args = parser.parse_args()
    dataset = "crafter-actions-v1"
    if args.command in ("collect", "collect-context"):
        record_wood = args.command == "collect-context"
        if not args.teacher:
            parser.error("collect requires --teacher")
        result = lessons.collect(
            PLAN,
            args.root,
            CONTEXT_DATASET if record_wood else dataset,
            lambda: crafter.CrafterAdapter("headless"),
            crafter.make_policy(args.teacher),
            context=wood if record_wood else None,
        )
    else:
        result = lessons.train(PLAN, args.root, dataset)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
