"""Running from an enemy and up a rock: let go once and teleport, or let go more often? Dev only, no game. Rule and result: README.md.

    python devtools/chase/stones.py try 1 13
    python devtools/chase/stones.py test 601 641 OUT.json     # once
    python devtools/chase/stones.py patch > more-drops.patch

The harsh hour of chase.py (a calm land has hardly any flight up a rock) with stones that she does not see coming, only felt while she flees. Invented: how many stones, and that a let-go brings her down
in only 4 of 10 tries, because she lands on a ledge or slides on. The escape is survival/leave.py itself with the change of ``changed()``.
"""

from __future__ import annotations

import difflib
import json
import random
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chase  # noqa: E402

FILE = HERE.parent / "survival" / "leave.py"
RULE = {
    "berth": 1,
    "hurry": 6.0,
    "low": 0.5,
    "statue": 0.7,
}  # what the explorer does since 2026-12-28
CHANGES = (
    ("longest=LONGEST_S, hurry=None, low=0.0) -> dict:\n    \"\"\"``look()``", "longest=LONGEST_S, hurry=None, low=0.0, drops=1, back=False) -> dict:\n    \"\"\"``look()``"),
    ("such as a teleport.\"\"\"\n", "such as a teleport.\n    ``drops``: on a rock it lets go so many times in a row before it gives up. ``back``: then it steps back the way it came, unless an enemy is there.\"\"\"\n"),
    ("turns, dropped, unread = [], 0, False, 0\n", "turns, dropped, unread, came = [], 0, 0, 0, None\n"),
    ("            if dropped:\n", "            if dropped >= drops:\n"),
    ("            dropped = True  # it ran up a rock: let go once and take another way\n            blocked, way =",
     "            dropped += 1  # it ran up a rock: let go and take another way\n            came = way if way is not None else came\n            blocked, way ="),
    ("            let_go()\n            continue\n        dropped = False\n",
     "            let_go()\n            if back and came is not None and not any(apart(came + 180, b) < 60 for b in s[\"bars\"]):\n                for _ in range(6):\n                    go((came + 180) % 360)\n                    sleep(LOOK_S)\n            continue\n        dropped = 0\n"),
)  # fmt: skip


def changed(text: str) -> str:
    for old, new in CHANGES:
        if text.count(old) != 1:
            raise SystemExit(f"leave.py is another version: {old[:70]!r} is there {text.count(old)} times")  # fmt: skip
        text = text.replace(old, new)
    return text


leave = types.ModuleType("leave_more_drops")
exec(compile(changed(FILE.read_text()), str(FILE), "exec"), leave.__dict__)


class Stones(chase.Hour):
    def __init__(self, seed: int, rule: dict, harsh: bool = False):
        super().__init__(seed, {**RULE, **rule}, harsh)
        self.dice, self.down = random.Random(seed + 5_000_000), 0.4 if harsh else 0.6
        n = 9000 if harsh else 5000
        self.stones = {(int(self.dice.uniform(120, self.size - 120)) // 2, int(self.dice.uniform(120, self.size - 120)) // 2) for _ in range(n)}  # fmt: skip
        self.fleeing, self.climb, self.foot = False, False, None
        self.count |= {"climbs": 0, "gave_up_on_a_rock": 0}

    def go(self, seconds: float, safe: bool = False) -> None:
        for _ in range(max(1, round(seconds / chase.DT))):
            way, before = self.way, list(self.pos)
            if self.climb:
                self.way = None  # on the rock she gets nowhere, and is an easy mark
            super().go(chase.DT, safe)
            self.way = way
            if self.fleeing and not self.climb and (int(self.pos[0]) // 2, int(self.pos[1]) // 2) in self.stones and (int(before[0]) // 2, int(before[1]) // 2) not in self.stones:  # fmt: skip
                self.climb, self.foot = True, before
                self.count["climbs"] += 1

    def escape(self) -> bool:
        def look():
            if self.fell or self.hp < self.rule["low"]:
                raise chase.Low
            return {"health": round(self.hp, 3), "walking": not self.climb, "bars": self.bars(), "pos": tuple(self.pos)}  # fmt: skip

        def go(way):
            self.way = way
            self.sprint = way is not None and (self.t - t0) % (leave.SPRINT_S + leave.REST_S) < leave.SPRINT_S  # fmt: skip
            self.go(0.1)
            return {"ok": True}

        def let_go():
            self.go(1.0)
            if self.climb and self.dice.random() < self.down:
                self.climb, self.pos = False, list(self.foot)

        t0, self.fleeing = self.t, True
        try:
            r = leave.leave(look, go, let_go, lambda: self.t, self.go, tuple(self.pos), self.visited[-200:],
                            lambda blocked: [w for w in chase.WAYS if self.free(w) and w not in blocked],
                            hurry=self.rule["hurry"], drops=self.rule.get("drops", 1), back=self.rule.get("back", False))  # fmt: skip
            self.count["gave_up_on_a_rock"] += r["why"] == "the walking screen is gone"
            return r["away"]
        except chase.Low:
            return False
        finally:
            self.way, self.sprint, self.fleeing, self.climb = None, False, False, False  # fmt: skip


RULES = {"today: 1 let-go": {}, "3 let-gos": {"drops": 3}, "3 let-gos, step back": {"drops": 3, "back": True}, "1 let-go, step back": {"back": True}}  # fmt: skip


def one(job) -> dict:
    seed, name, rule, harsh = job
    return {"seed": seed, "rule": name, "harsh": harsh, **Stones(seed, rule, harsh).play()}  # fmt: skip


def play(seeds, cores: int = 4) -> list:
    from multiprocessing import Pool

    with Pool(cores) as p:
        return p.map(one, [(s, n, r, h) for s in seeds for n, r in RULES.items() for h in (True,)], chunksize=1)  # fmt: skip


if __name__ == "__main__":
    if sys.argv[1] == "patch":
        old, name = FILE.read_text(), "devtools/survival/leave.py"
        sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), changed(old).splitlines(True), "a/" + name, "b/" + name))  # fmt: skip
    elif sys.argv[1] == "try":
        chase.table(play(range(int(sys.argv[2]), int(sys.argv[3]))))
    else:
        out = Path(sys.argv[4])
        if out.exists():
            raise SystemExit(f"{out} is already there: the test is played once")
        rows = play(range(int(sys.argv[2]), int(sys.argv[3])))
        out.write_text(json.dumps(rows))
        chase.table(rows)
