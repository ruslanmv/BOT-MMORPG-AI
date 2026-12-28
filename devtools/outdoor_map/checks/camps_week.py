"""A made-up week of level-up play: the camp memory against going round all places in turn. No game. The rule is in ../CAMPS.md.

python devtools/outdoor_map/checks/camps_week.py 1 41        # building weeks, the end is not included
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import camps  # noqa: E402

H = 3600.0
PLACES = [n for n, _ in camps.CANDIDATES] + ["Galesong Hill", "Cider Lake"]


class World:
    """Camps that fill again after a hidden time."""

    def __init__(self, seed):
        r = self.r = random.Random(seed)
        self.names = PLACES[: r.randint(4, 7)]
        self.size = {n: r.randint(1, 4) for n in self.names}
        self.travel = {n: r.uniform(30, 150) for n in self.names}
        self.full_at = {n: 0.0 for n in self.names}

    def go(self, n, t) -> int:
        if t < self.full_at[n]:
            return 0
        self.full_at[n] = t + self.r.uniform(8, 30) * H
        return self.size[n]


def week(seed, memory: bool) -> dict:
    w, m = World(seed), camps.Camps()
    for n in w.names:  # a person has checked every place once, before the week
        c = m.add(n, n, waypoint_ok=True, way_back_ok=True, route=[[0, 0], [10, 0]])
        m.saw(c, -1.0, [30, 30], w.size[n])
    met = empty = visits = 0
    turn, played = 0, 0.0
    for day in range(7):
        t = start = day * 24 * H + 18 * H
        while t < start + 2 * H:
            if memory:
                n = m.next(t)["camp"]
                if n is None:
                    break  # nothing worth a visit: she stops
            else:
                n, turn = w.names[turn % len(w.names)], turn + 1
            t += w.travel[n]
            k = w.go(n, t)
            minutes = 4.0
            c = m.camps[n]
            if k:
                m.saw(c, t, [30, 30], k)
            t += minutes * 60
            m.visit(c, t, minutes, w.travel[n], encounters=k, back=True)
            (m.cleared if k else m.empty)(c, t)
            met, empty, visits = met + k, empty + (not k), visits + 1
        played += t - start
    return {"met": met, "empty": empty, "visits": visits, "hours": round(played / H, 2)}


def compare(a, b) -> dict:
    out = {}
    for name, memory in (("in_turn", False), ("memory", True)):
        rows = [week(s, memory) for s in range(a, b)]
        out[name] = {k: round(sum(r[k] for r in rows) / len(rows), 2) for k in rows[0]}
    old, new = out["in_turn"], out["memory"]
    out["weeks"] = [a, b - 1]
    out["empty_share_of_before"] = round(new["empty"] / max(old["empty"], 1e-9), 3)
    out["met_share_of_before"] = round(new["met"] / max(old["met"], 1e-9), 3)
    out["pass"] = out["empty_share_of_before"] <= 0.5 and out["met_share_of_before"] >= 0.9  # fmt: skip
    return out


if __name__ == "__main__":
    print(json.dumps(compare(int(sys.argv[1]), int(sys.argv[2]))))
