"""Developer-only teacher and matched comparisons for the last-nine task."""

from __future__ import annotations

import random
from pathlib import Path

from bot_mmorpg.plugins.gameplay import foobillard_shots as game
from bot_mmorpg.plugins.gameplay.neural_ranker import NeuralRanker

ID = "foobillard"
TITLE = "FooBillard++"
PLAN = "docs/foobillard-task.md"
PLAN_SHA256 = "52d1f0fc0d1cdc22577f1ef9ca8117070ea3717fcf199d413f8a6ee21b5bff48"
ACTIONS, FEATURES = game.ACTIONS, game.FEATURES
COUNTS = {"teach": 1024, "check": 128, "final": 240}
SOURCES = (
    "devtools/foobillard/pilot.py",
    "devtools/foobillard/native/shot.c",
    "devtools/foobillard/native/build.py",
    "src/bot_mmorpg/plugins/gameplay/foobillard_shots.py",
)
HEADLINE = "Can the AI sink the last nine without scratching?"


def engine() -> Path:
    return game.engine_path()


def teacher(rows, results):
    """Choose a clean pot first, then prefer a smaller cut and shorter travel."""
    return max(
        range(len(rows)),
        key=lambda i: (
            results[i].won,
            not results[i].scratch,
            results[i].contact,
            rows[i][0] - 0.08 * rows[i][2],
        ),
    )


def _demonstrate(split):
    tables = [game.layout(split, i) for i in range(COUNTS[split])]
    batch = game.shoot((table, i) for table in tables for i in range(len(ACTIONS)))
    for index, table in enumerate(tables):
        rows = game.features(table)
        start = index * len(ACTIONS)
        trials = batch[start : start + len(ACTIONS)]
        label = teacher(rows, trials)
        yield rows, label, trials[label]


def lessons():
    return [(rows, label, result.won) for rows, label, result in _demonstrate("teach")]


def validate():
    won = sum(result.won for _, _, result in _demonstrate("check"))
    n = COUNTS["check"]
    if 4 * won < 3 * n:
        raise ValueError(f"Teacher failed on check layouts ({won}/{n})")
    return {"teacher_wins": won, "trials": n}


def benchmark(student, split):
    """Run selected shots separately. Only the teacher sees counterfactual outcomes."""
    if split not in ("check", "final"):
        raise ValueError("Unknown comparison")
    ranker = NeuralRanker(student, actions=ACTIONS, features=FEATURES)
    n = COUNTS[split]
    tables = [game.layout(split, i) for i in range(n)]
    x = [game.features(t) for t in tables]
    choices = {
        "student": [ranker.predict(row) for row in x],
        "random": [
            random.Random(f"uniform/{split}/{i}").randrange(len(ACTIONS))
            for i in range(n)
        ],
        "nearest": [min(range(len(ACTIONS)), key=lambda j: row[j][2]) for row in x],
        "smallest_cut": [
            max(range(len(ACTIONS)), key=lambda j: row[j][0]) for row in x
        ],
    }
    played = {name: game.shoot(zip(tables, ids)) for name, ids in choices.items()}
    demos = list(_demonstrate(split))
    choices["teacher"] = [label for _, label, _ in demos]
    played["teacher"] = [result for _, _, result in demos]
    scores = {
        name: {
            "wins": sum(r.won for r in results),
            "scratches": sum(r.scratch for r in results),
        }
        for name, results in played.items()
    }
    trace = [
        {
            name: [choices[name][i], results[i].won, results[i].scratch]
            for name, results in played.items()
        }
        for i in range(n)
    ]
    return scores, trace


def passed(scores, n):
    wins = scores["student"]["wins"]
    return (
        100 * wins >= 70 * n
        and 100 * (wins - scores["random"]["wins"]) >= 25 * n
        and 100 * (wins - scores["nearest"]["wins"]) >= 15 * n
        and 100 * scores["student"]["scratches"] <= 10 * n
    )


def verify_play(data_root):
    from .app_check import verify_play as check

    return check(data_root)


VIDEO = [
    "Internal shot practice only. Use real Play footage. Disclose the local engine and our overhead view.",
    "Show the outcome in three seconds. Explain the AI picks a pocket and geometry sets aim and power.",
    "Do not imply a full match, vision-only control, public download or retail window.",
    "Follow docs/video-handoff/how-to-series.md for two 45–60 second cuts, voice and captions.",
    "No QR or game music. Close with BOT-MMORPG-AI. Send both cuts to the owner before release.",
]
