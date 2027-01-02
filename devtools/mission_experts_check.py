"""One fixed paired MissionWorld check. See docs/mission-active-task.md."""

from __future__ import annotations

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import torch

from bot_mmorpg.plugins.mission import policies
from bot_mmorpg.plugins.mission.world import ACTIONS
from devtools.mission_batch import run_batch
from devtools.mission_compare import run, summarize
from devtools.mission_experts import (
    ARCHIVED,
    ARMS,
    CHECK,
    KINDS,
    SEEDS,
    SHARED,
    check_splits,
    digest,
    load_model,
    write,
)
from devtools.mission_experts_diagnostics import diagnostics

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "docs/mission-active-freeze.json"


class RandomScores(policies.ModelPlayer):
    """Replace scores with uniform choices. Preserve recovery and cooldown accounting."""

    def __init__(self):
        self.rng = random.Random(17)
        self.name = "ablation"

    def reset(self, kind):
        self.kind = kind
        self.skills = policies.SkillManager()

    def propose(self, frame):
        return self.skills.check(self.rng.randrange(len(ACTIONS)))


def freeze(root):
    check_splits()
    trained = root / "trained"
    hashes = {
        f"{arm}-{seed}": digest(trained / f"{arm}-{seed}.pt")
        for arm in ARMS
        for seed in SEEDS
    }
    if json.loads((trained / "training.json").read_text())["hashes"] != hashes:
        raise ValueError("Missing or modified model")
    if digest(root / (ARCHIVED[:16] + ".pt")) != ARCHIVED:
        raise ValueError("Wrong baseline")
    source = [
        *sorted((ROOT / "devtools").glob("mission*.py")),
        *sorted((ROOT / "src/bot_mmorpg/plugins/mission").glob("*.py")),
        ROOT / "docs/mission-experts-task.md",
        ROOT / "docs/mission-active-task.md",
        ROOT / "src/bot_mmorpg/config/game_permissions.py",
        ROOT / "game_profiles/permissions.json",
    ]
    return {
        "sources": {p.relative_to(ROOT).as_posix(): digest(p) for p in source},
        "models": hashes,
        "archived": ARCHIVED,
    }


def paired(left, right):
    if [(r["mission"], r["seed"]) for r in left] != [
        (r["mission"], r["seed"]) for r in right
    ]:
        raise ValueError("Unpaired reports")
    return {
        "gained": sum(
            a["completed"] and not b["completed"] for a, b in zip(left, right)
        ),
        "lost": sum(b["completed"] and not a["completed"] for a, b in zip(left, right)),
    }


def score(rows, diagnostic):
    scores = {}
    for name, by_kind in rows.items():
        scores[name] = {}
        for kind in KINDS:
            data = by_kind[kind]
            if [(r["mission"], r["seed"]) for r in data] != [(kind, i) for i in CHECK]:
                raise ValueError("Missing, unordered or duplicate missions")
            stats = summarize(data)
            stats["falls"] = sum(
                a["end"] == "fell" for r in data for a in r["attempt_log"]
            )
            stats["timeouts"] = sum(r["status"] == "time_budget" for r in data)
            scores[name][kind] = stats
    gates = {}
    for seed in SEEDS:
        name = f"experts-{seed}"
        rivals = ["archived", f"single-{seed}", "ablation"]
        by_kind = {}
        for kind, stats in scores[name].items():
            wins = stats["completed"]
            by_kind[kind] = {
                "passes": wins >= 36
                and wins >= scores["random"][kind]["completed"] + 18
                and not stats["action_attempt_step_violations"]
                and not stats["timeouts"],
                "paired": {
                    other: paired(rows[name][kind], rows[other][kind])
                    for other in rivals
                },
            }
        better = {
            other: sum(
                g["paired"][other]["gained"] - g["paired"][other]["lost"]
                for g in by_kind.values()
            )
            > 0
            for other in rivals
        }
        gates[name] = {
            "per_kind": by_kind,
            "beats": better,
            "vs_unmasked": {
                k: paired(rows[name][k], rows[f"unmasked-{seed}"][k]) for k in KINDS
            },
            "passed": all(g["passes"] for g in by_kind.values())
            and all(better.values()),
        }
    return {
        "scores": scores,
        "gates": gates,
        "diagnostics": diagnostic,
        "passed": diagnostic["auc_pass"]
        and diagnostic["timing_pass"]
        and all(g["passed"] for g in gates.values()),
    }


def evaluate(root):
    torch.set_num_threads(1)
    stamp = json.loads(LOCK.read_text())
    if freeze(root) != stamp:
        raise ValueError("Frozen weights or source changed")
    result = root / "comparison"
    result.mkdir()  # A second launch cannot overwrite the one-time check.
    trained = root / "trained"
    models = {
        (arm, seed): load_model(
            trained / f"{arm}-{seed}.pt",
            arm in SHARED,
            stamp["models"][f"{arm}-{seed}"],
        )
        for arm in ARMS
        for seed in SEEDS
    }
    archived = load_model(root / (ARCHIVED[:16] + ".pt"), expected=ARCHIVED)
    controls = {
        "teacher": policies.Teacher(),
        "random": policies.RandomPlayer(0),
        "ablation": RandomScores(),
    }
    neural = {
        "archived": archived,
        **{
            f"{arm}-{seed}": models[arm, seed]
            for seed in SEEDS
            for arm in ("single", *SHARED)
        },
    }

    def play(name):
        by_kind = {}
        for kind in KINDS:
            data = (
                [run(controls[name], kind, s) for s in CHECK]
                if name in controls
                else run_batch(neural[name], name, kind, CHECK)
            )
            by_kind[kind] = data
            write(result / f"{name}-{kind}.json", data)
            print(name, kind, summarize(data), flush=True)
        return by_kind

    rows = {name: play(name) for name in controls}
    # Each worker owns a complete player. Preserve per-player order and
    # join both workers before the single-thread timing measurements.
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows.update(zip(neural, pool.map(play, neural)))
    diagnostic = diagnostics(models, archived, CHECK)
    summary = score(rows, diagnostic)
    if freeze(root) != stamp:
        raise ValueError("Source or weights changed during the comparison")
    write(result / "summary.json", summary)
    print("PASS" if summary["passed"] else "FAIL", flush=True)
    return summary["passed"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "check"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        write(LOCK, freeze(args.root))
    elif not evaluate(args.root):
        raise SystemExit(1)
