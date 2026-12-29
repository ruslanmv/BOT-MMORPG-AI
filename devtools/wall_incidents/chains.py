"""What happens between coming off a rock and hanging on the next one a few seconds later? Notes only (no recording, seconds), prints counts, no place, no name. Sends nothing to the game.

    python devtools/wall_incidents/chains.py RUN_FOLDER [RUN_FOLDER ...]

A chain: incidents (lines of not_walking.jsonl) with less than 8 s between coming off and the next. For every link after the first:
  between   walked: at least one walking note between the two; nothing: not one (she was hardly off, or the walking picture flickered)
  turned    the way she walked now against the way she walked before the last rock: same (50 degrees), side (to 110), back (more)
  moved     map pixels between the two places: under 3, 3 to 10, more
  to_target the way was within 50 degrees of her target; away; none (no target written down)
  score     what the walking picture scored when she let go: near (0.45 to 0.55, a doubtful one) or low
Beside it: the same for the first incident of every chain, how long the chains are, how many runs hold them, and the seconds from off to on."""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from incidents import AFTER_S, lines, off  # noqa: E402


def ended(e) -> float:
    return e["t"] + 2.5 * max(1, len(e.get("scores", [])) - 1)


def note(notes, t, since=3.0):
    r = [r for r in notes if 0 <= t - r["t"] <= since]
    return r[-1] if r else None


def aim(r) -> str:
    q = r.get("target") if r else None
    if not isinstance(q, (list, tuple)) or len(q) != 2:
        return "none"
    dx, dy = q[0] - r["at"][0], q[1] - r["at"][1]
    return "to_target" if off(math.degrees(math.atan2(dx, -dy)), r["way"]) <= 50 else "away"  # fmt: skip


def links(incidents, notes) -> tuple:
    """(rows of the links, lengths of the chains, rows of the first ones)"""
    notes = [r for r in notes if r.get("at") and r.get("way") is not None]
    rows, long, first = [], [], []
    seen = (
        None  # the newest note before the last rock, kept while nothing new is written
    )
    for i, e in enumerate(incidents):
        gap = e["t"] - ended(incidents[i - 1]) if i else math.inf
        r = note(notes, e["t"])
        near = "near" if e.get("scores", [0])[0] >= 0.45 else "low"
        if gap >= AFTER_S:
            long.append(1)
            first.append({"aim": aim(r), "score": near})
            seen = r
            continue
        long[-1] += 1
        new = [x for x in notes if ended(incidents[i - 1]) - 1.0 <= x["t"] <= e["t"]]
        now = new[-1] if new else None
        row = {"gap": gap, "between": "walked" if now else "nothing", "score": near, "aim": aim(now)}  # fmt: skip
        if now and seen:
            a = off(now["way"], seen["way"])
            d = float(np.hypot(*np.subtract(now["at"], seen["at"])))
            row["turned"] = "same" if a <= 50 else "side" if a <= 110 else "back"
            row["moved"] = "under 3" if d < 3 else "3 to 10" if d <= 10 else "more"
        rows.append(row)
        seen = now or seen
    return rows, long, first


def main(argv=None) -> dict:
    runs = [Path(x) for x in (argv if argv is not None else sys.argv[1:])]
    rows, long, first, held = [], [], [], 0
    for run in runs:
        a, b, c = links(lines(run / "not_walking.jsonl"), lines(run / "steps.jsonl"))
        rows, long, first, held = rows + a, long + b, first + c, held + bool(a)
    say = {"runs": len(runs), "runs_with_chains": held, "incidents": sum(long), "links": len(rows)}  # fmt: skip
    for k in ("between", "turned", "moved", "aim", "score"):
        say[k] = dict(Counter(r[k] for r in rows if k in r).most_common())
    say["turned_and_moved"] = dict(Counter(f"{r['turned']}, {r['moved']}" for r in rows if "turned" in r).most_common())  # fmt: skip
    say["first_aim"] = dict(Counter(r["aim"] for r in first).most_common())
    say["first_score"] = dict(Counter(r["score"] for r in first).most_common())
    say["chain_lengths"] = dict(sorted(Counter(min(x, 10) for x in long).items()))
    say["seconds_off_to_on"] = [round(float(v), 1) for v in np.quantile([r["gap"] for r in rows], (0.1, 0.25, 0.5, 0.75, 0.9))] if rows else None  # fmt: skip
    print(json.dumps(say))
    return say


if __name__ == "__main__":
    main()
