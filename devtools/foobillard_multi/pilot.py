"""A teacher labels every called shot. Only the neural scorer chooses in Play."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import random

from bot_mmorpg.plugins.gameplay import foobillard_multi_shots as game
from bot_mmorpg.plugins.gameplay.neural_ranker import NeuralRanker
from devtools.play.shot_outcomes import fit as fit

ID = "foobillard_multi"
TITLE = "FooBillard++"
PLAN = "docs/foobillard-multi-task.md"
PLAN_SHA256 = "c42237c1f4f1cc0813c63f26904eb46700ce72ebc9d903aaf93e747692d1716a"
ACTIONS, FEATURES = game.ACTIONS, game.FEATURES
COUNTS = dict(teach=1024, check=160, final=300)
SOURCES = (
    "devtools/foobillard_multi/pilot.py",
    "devtools/foobillard_multi/native/shot.c",
    "devtools/foobillard_multi/native/build.py",
    "devtools/foobillard/native/build.py",
    "devtools/play/shot_outcomes.py",
    "src/bot_mmorpg/plugins/gameplay/foobillard_multi_shots.py",
    "src/bot_mmorpg/plugins/gameplay/foobillard_shots.py",
)
HEADLINE = "Can the AI pick the ball, pocket and power with two blockers?"
VIDEO = [
    "Private owner review. Capture the verified Split the pack card and genuine practice shots.",
    "Show a clean pot first, one mistake and the frozen clean-pot score. Identify selected shots.",
    "The network reads coordinates, picks a target, pocket and power. Geometry sets the aim.",
    "Use the supplied app view. No retail window, full rack or public availability claims.",
    "Follow docs/video-handoff/how-to-series.md for wide and phone cuts, voice and captions.",
    "No QR or game music. Close with BOT-MMORPG-AI. Send both drafts to the owner.",
]
engine = game.engine_path


def _attempts(tables):
    # Bound memory and preserve table order independently of worker completion.
    def batch(chunk):
        return game.shoot((table, i) for table in chunk for i in range(len(ACTIONS)))

    with ThreadPoolExecutor(max_workers=2) as pool:
        chunks = (tables[i : i + 16] for i in range(0, len(tables), 16))
        for results in pool.map(batch, chunks):
            for start in range(0, len(results), len(ACTIONS)):
                yield results[start : start + len(ACTIONS)]


def _tables(split):
    return [game.layout(split, i) for i in range(COUNTS[split])]


def teacher(attempts):
    # Use the softest clean shot. Break ties deterministically. Keep unsolved layouts.
    return max(
        attempts,
        key=lambda r: (
            r.won,
            not r.scratch,
            r.first == game.decode(r.action)[0],
            -game.decode(r.action)[2],
        ),
    )


def validate():
    wins = sum(teacher(group).won for group in _attempts(_tables("check")))
    if 5 * wins < 4 * COUNTS["check"]:
        raise ValueError(f"Teacher failed with {wins} clean pots")
    return {"teacher_wins": wins, "trials": COUNTS["check"]}


def lessons():
    tables = _tables("teach")
    return [
        (game.features(t), [r.won for r in results], teacher(results).won)
        for t, results in zip(tables, _attempts(tables))
    ]


def _angle(rows, avoid):
    options = range(1, len(ACTIONS), 3)
    if avoid:
        clear = [a for a in options if min(rows[a][7:9]) >= 0]
        if clear:
            options = clear
    return max(options, key=lambda a: rows[a][0])


def _summary(results):
    return dict(
        wins=sum(r.won for r in results),
        scratches=sum(r.scratch for r in results),
        blocked_wins=sum(r.won for r in results[1::2]),
        powers=[
            sum(game.decode(r.action)[2] == p for r in results) for p in game.POWERS
        ],
        targets=[sum(game.decode(r.action)[0] == t for r in results) for t in (1, 2)],
    )


def benchmark(student, split):
    """Lock each player's actions before the teacher tests counterfactuals."""
    if split not in ("check", "final"):
        raise ValueError("Invalid comparison split")
    tables = _tables(split)
    rows = [game.features(t) for t in tables]
    net = NeuralRanker(student, actions=ACTIONS, features=FEATURES)
    chosen = [net.predict(x) for x in rows]
    decisions = {
        "student": chosen,
        "fixed_medium": [a - a % 3 + 1 for a in chosen],
        "smallest_cut": [_angle(x, False) for x in rows],
        "clear_lane": [_angle(x, True) for x in rows],
        "random": [
            random.Random(f"multi-choice/{split}/{i}").randrange(len(ACTIONS))
            for i in range(len(rows))
        ],
    }
    played = {k: game.shoot(zip(tables, v)) for k, v in decisions.items()}
    played["teacher"] = []
    for i, group in enumerate(_attempts(tables)):
        for name, ids in decisions.items():
            if played[name][i] != group[ids[i]]:
                raise ValueError("Outcome changed on independent simulation")
        played["teacher"].append(teacher(group))
    scores = {name: _summary(results) for name, results in played.items()}
    for name in ("fixed_medium", "clear_lane", "smallest_cut"):
        pair = list(zip(played["student"], played[name]))
        scores[name]["student_only"] = sum(a.won and not b.won for a, b in pair)
        scores[name]["baseline_only"] = sum(b.won and not a.won for a, b in pair)
    trace = [
        {
            name: [r.action, r.first, r.pockets, r.won]
            for name, results in played.items()
            for r in [results[i]]
        }
        for i in range(len(rows))
    ]
    return scores, trace


def passed(scores, n):
    s = scores["student"]
    wins = s["wins"]
    return (
        100 * wins >= 70 * n
        and 100 * s["blocked_wins"] >= 55 * (n // 2)
        and 100 * s["scratches"] <= 10 * n
        and 100 * (wins - scores["random"]["wins"]) >= 25 * n
        and 100 * (wins - scores["smallest_cut"]["wins"]) >= 10 * n
        and sum(s["powers"]) == sum(s["targets"]) == n
        and sum(10 * k >= n for k in s["powers"]) >= 2
        and 10 * min(s["targets"]) >= n
    )


def verify_play(data_root):
    from .app_check import verify_play as check

    return check(data_root)
