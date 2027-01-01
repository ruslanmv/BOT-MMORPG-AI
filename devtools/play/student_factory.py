"""One offline handoff entry point for Codex, ChatGPT and Claude Code.

Only read model data and existing scores. Never rerun evaluation or publish.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from bot_mmorpg.plugins.gameplay import local_student, neural_preview
from devtools.crafter import student_check
from devtools.minigrid import doorkey, pilot

GAMES = {
    "crafter": (
        "docs/crafter-student-task.md",
        "devtools.crafter.student",
        "ModelHub local preview",
    ),
    "minigrid": (
        "docs/minigrid-ranker-task.md",
        "devtools.minigrid.pilot",
        "Research only",
    ),
}
MINIGRID_FREEZE = "edf999594e79f026bee9fb05c3815e78df8760c55c17be805dd5549aa0fdd4f4"
MINIGRID_RUNS = "93e79d7de5f0f3302ba4d7c124220f3a0864f15a13c508f03eeb27544bd9369e"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(game, source):
    """Match the two immutable pilots and recompute outcomes from paired rows."""
    if game == "crafter":
        local_student.checked_model(source)
        report = json.loads((source / "summary.json").read_text())
        student_check.check_freeze(report["hashes"])
        expected = student_check.score(report["worlds"], "compare")
        if (
            any(report[k] != v for k, v in expected.items())
            or expected["verdict"] != "PASS"
        ):
            raise ValueError("the paired score does not match")
        return {
            "sha256": local_student.MODEL,
            "scores": expected["scores"],
            "app": GAMES[game][2],
        }
    if game != "minigrid":
        raise ValueError("unknown recipe")
    if (
        digest(source / "freeze.json") != MINIGRID_FREEZE
        or digest(source / "runs.jsonl") != MINIGRID_RUNS
    ):
        raise ValueError("MiniGrid evidence changed")
    freeze = json.loads((source / "freeze.json").read_text())
    if freeze["hashes"] != pilot.fingerprints(source):
        raise ValueError("MiniGrid model or code changed")
    doorkey.Player(json.loads((source / "model.pth").read_text()))
    rows = [
        json.loads(line) for line in (source / "runs.jsonl").read_text().splitlines()
    ]
    result = {}
    for size, seeds in pilot.CHECK.items():
        scores = {}
        for role in ("student", "script", "random"):
            trials = [r for r in rows if r["size"] == size and r["player"] == role]
            if [r["seed"] for r in trials] != list(seeds):
                raise ValueError("incomplete MiniGrid evidence")
            scores[role] = pilot.score(trials)
        wins = scores["student"]["wins"]
        if wins < 32 or wins - scores["random"]["wins"] < 8:
            raise ValueError("MiniGrid practice failed")
        result[str(size)] = dict(scores, passed=True)
    if result != json.loads((source / "report.json").read_text()):
        raise ValueError("MiniGrid report differs from the paired results")
    return {
        "sha256": freeze["hashes"]["model.pth"],
        "scores": result,
        "app": GAMES[game][2],
    }


def stage(source, root):
    """Place only the checked data pair in an empty private app slot."""
    verify("crafter", source)
    target = root / local_student.FOLDER
    if target.exists():
        local_student.checked_model(target)
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        pending = Path(tmp) / "candidate"
        pending.mkdir()
        for file in ("student.json", "summary.json"):
            (pending / file).write_bytes((source / file).read_bytes())
        local_student.checked_model(pending)
        pending.rename(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    check = commands.add_parser("verify")
    check.add_argument("game", choices=GAMES)
    check.add_argument("source", type=Path)
    install = commands.add_parser("stage-crafter")
    install.add_argument("source", type=Path)
    install.add_argument("--data-root", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "status":
        report = {
            name: dict(
                plan="docs/neural-students-task.md",
                trainer="devtools.play.neural_students",
                architecture="action-mlp-tanh32.v1",
                app="Local neural preview"
                if name in neural_preview.PINS
                else "No reviewed neural preview",
                published=False,
                weights_sha256=neural_preview.PINS.get(name, (None,))[0],
                next_step="Verify saved practice results. Do not repeat the held-out worlds."
                if name in neural_preview.PINS
                else "Review the training plan before a run.",
                linear_experiment=dict(plan=plan, trainer=module, app=app),
            )
            for name, (plan, module, app) in GAMES.items()
        }
    elif args.command == "verify":
        report = verify(args.game, args.source)
    else:
        report = {
            "preview": str(stage(args.source, args.data_root)),
            "next_step": "Restart the test app. Choose ModelHub → My models → Play.",
        }
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
