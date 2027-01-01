"""Replay the 560 published survival cases offline, with no game or recordings.

    python devtools/survival/check_560.py --jsonl cases.jsonl

Require all 560 results, zero new falls, zero false wins and zero quiet ends
in danger. Resuming with a member down also fails. Report handoffs separately.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import practice


def cases():
    for name, setup in practice.SCENES.items():
        full = setup.get("health", 1) == 1 and not setup.get("down")
        for seed in range(1, 11):
            yield "full" if full else "injured", name, seed
    for first, last in ((4001, 4100), (5001, 5200)):
        for seed in range(first, last + 1):
            yield f"{first}-{last}", None, seed


def run(name, seed):
    if name is None:
        world = practice.rough(seed)
        name = world.story
        down = [s for s, hp in world.everyone.items() if hp == 0]
        result = practice.play(world)
    else:
        down = sorted(practice.SCENES[name].get("down", ()))
        result = practice.scene(name, seed)
    mind = result["engine"].mind
    # The simulator never revives a fallen member. Its fall count excludes
    # members already down at the start, unlike the portrait detector.
    falls = result["fell"]
    return {
        "scenario": name,
        "initially_down": down,
        "new_falls": falls,
        "fall_free": falls == 0,
        "no_enemies_left_without_loss": result["left"] == 0 and not falls,
        "wins_reported": result["won"],
        "gone_unconfirmed": result["gone"],
        "false_win": result["false_win"],
        "quiet_end": result["quiet_end"],
        "takeover": "take over" in result["end"],
        "started_with_member_down": bool(down),
        "resumed_with_member_down": bool(down or falls)
        and "RESUME" in result["states"],
        "end": result["end"],
        "reported_falls": mind.team.count["fell"],
        "heal_failed": mind.team.count["heal_failed"],
        "final_state": mind.state,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jsonl", type=Path, help="write one record per case")
    args = parser.parse_args()
    rows = []
    totals = {}
    failures = 0
    for batch, name, seed in cases():
        row = dict(batch=batch, scenario=name, seed=seed)
        try:
            row.update(run(name, seed))
        except Exception as exc:
            row["error"] = repr(exc)
        if any(
            row.get(k)
            for k in (
                "error",
                "new_falls",
                "false_win",
                "quiet_end",
                "resumed_with_member_down",
            )
        ):
            print(json.dumps(row), flush=True)
            failures += 1
        counts = totals.setdefault(batch, Counter())
        counts["runs"] += 1
        counts.update(
            {k: int(v) for k, v in row.items() if k != "seed" and isinstance(v, int)}
        )
        rows.append(row)
    if args.jsonl:
        args.jsonl.write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
        )
    passed = len(rows) == 560 and failures == 0
    print(
        json.dumps(
            dict(batches=totals, runs=len(rows), failures=failures, passed=passed)
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
