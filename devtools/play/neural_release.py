"""Verify fixed evidence and export only student data to a private preview.

This does not upload, publish, approve or change the store. A new task has
to earn a reviewed source pin before it can enter this path.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from bot_mmorpg.plugins.gameplay import neural_player, neural_preview
from devtools.play import neural_students as run

WEIGHTS = "student.json"
REPORT = "report.json"
FILES = (WEIGHTS, REPORT)


def verify(game, source):
    """Match reviewed bytes and recompute the practice verdict, without play."""
    model = neural_preview.checked_model(source, game)
    neural_player.Player(game, model)
    report = run.read(source / REPORT)
    stamp = run.read(run.PIN)[game]
    if (
        stamp["weights_sha256"] != report["weights_sha256"]
        or stamp["plan_sha256"] != run.sha(run.PLAN)
        or run.read(source / "freeze.json") != stamp
        or run.sha(source / "training.json") != stamp["training_sha256"]
        or run.sha(source / "trials.jsonl") != report["trials_sha256"]
    ):
        raise ValueError("unverified student, plan, training or trials")
    for path, digest in stamp["sources"].items():
        if run.sha(run.ROOT / path) != digest:
            raise ValueError("frozen implementation changed")
    rows = {name: [] for name in run.CHECK[game]}
    for line in (source / "trials.jsonl").read_text().splitlines():
        trial = json.loads(line)
        if trial["group"] not in rows:
            raise ValueError("unexpected trial group")
        rows[trial["group"]].append(trial["results"])
    result = run.summarize(game, rows, True)
    if result["verdict"] != "PASS" or result["scores"] != report["scores"]:
        raise ValueError("paired results do not match")
    return report


def check_export(game, source):
    """Do not allow a teacher or executable payload alongside the data pair."""
    if set(p.name for p in source.iterdir()) != set(FILES):
        raise ValueError("only student.json and report.json may ship")
    model = neural_preview.checked_model(source, game)
    neural_player.Player(game, model)
    return run.sha(source / WEIGHTS)


def stage(game, source, data_root):
    """Copy only pinned student data. Never copy a teacher or overwrite user data."""
    verify(game, source)
    return install_pair(game, source, data_root)


def install_pair(game, source, data_root):
    """Only install exact pinned data that already passed developer review."""
    if game not in neural_preview.PINS:
        raise ValueError("unknown or unreviewed game")
    parent = data_root / neural_preview.FOLDER
    if parent.is_symlink():
        raise ValueError("invalid preview folder")
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / game
    if target.exists():
        check_export(game, target)
        return target
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        pending = Path(tmp) / "candidate"
        pending.mkdir()
        for name in FILES:
            (pending / name).write_bytes((source / name).read_bytes())
        check_export(game, pending)
        pending.rename(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "stage", "check-export"))
    parser.add_argument("game", choices=run.GAMES)
    parser.add_argument("source", type=Path)
    parser.add_argument("--data-root", type=Path)
    args = parser.parse_args()
    if args.command == "stage":
        if not args.data_root:
            parser.error("stage needs --data-root")
        result = {"private_preview": str(stage(args.game, args.source, args.data_root))}
    elif args.command == "check-export":
        result = {"weights_sha256": check_export(args.game, args.source)}
    else:
        result = verify(args.game, args.source)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
