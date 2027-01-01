"""Learn action choices from offline Crafter demonstrations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from bot_mmorpg.plugins.gameplay.crafter_student import (
    ACTIONS,
    CODES,
    FEATURES,
    Encoder,
    Student,
)
from devtools.crafter.evaluate import FREEZE, sha, write
from devtools.crafter.lessons import CONTEXT_DATASET, PLAN
from devtools.play import ranker


def train(root, teacher, out):
    source = teacher / "model.pth"
    if sha(source) != json.loads(FREEZE.read_text())["weights"]:
        raise ValueError("use the frozen Crafter perception model")
    if (
        PLAN.actions != {a: {"move": code} for a, code in zip(ACTIONS, CODES)}
        or tuple(PLAN.actions) != ACTIONS
    ):
        raise ValueError("local controls differ from the student")
    terrain = json.loads(source.read_text())
    model, report = ranker.train(
        PLAN, root, CONTEXT_DATASET, 24, FEATURES, lambda: Encoder(terrain)
    )
    checkpoint = dict(schema="crafter-student.v1", terrain=terrain, ranker=model)
    Student(checkpoint)
    out.mkdir(parents=True, exist_ok=False)
    write(out / "student.json", checkpoint)
    report["student_sha256"] = sha(out / "student.json")
    report["lessons_sha256"] = sha(
        root / "premium/datasets" / CONTEXT_DATASET / "manifest.json"
    )
    write(out / "training.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "teacher", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    print(json.dumps(train(**vars(parser.parse_args())), indent=2))
