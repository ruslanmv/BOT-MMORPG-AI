"""How many fighters are found, and how many answers are right, for each sureness mark, arena and size.

    XON_EYES=<weights> python devtools/xonotic_fighter/diagnose/found_by_sureness.py <clips folder>

Shows whether the eyes do not see a fighter at all or see it but are not sure enough. The player aims
from 0.65 and shoots from 0.80 (motor.py). Practice clips only: this
looks at mistakes, it is no final result. Run from the repository root with PYTHONPATH="src;.".
"""

import dataclasses
import os
import sys
from collections import defaultdict
from pathlib import Path

import torch

from devtools.xonotic_fighter.temporal import learn as l

torch.set_num_threads(2)
dev = "cuda" if torch.cuda.is_available() else "cpu"
state = torch.load(os.environ["XON_EYES"], map_location="cpu", weights_only=True)
net = l.load_eyes(state).to(dev).eval()


class Once:
    """Looks at every picture once and remembers the answer: the marks then cost nearly nothing."""

    def __init__(self):
        self.answers, self.at = [], 0

    def __call__(self, x, motion, state, temporal=False):
        if self.at == len(self.answers):
            o = net(x, motion, None, temporal=False)
            self.answers.append(
                o._replace(screen=o.screen.cpu(), team=o.team.cpu(), fused=o.fused.cpu(), local=None)
                if hasattr(o, "_replace")
                else dataclasses.replace(o, screen=o.screen.cpu(), team=o.team.cpu(), fused=o.fused.cpu(), local=None)
            )  # fmt: skip
        self.at += 1
        return self.answers[self.at - 1]


arenas = defaultdict(list)
for c in l.load(Path(sys.argv[1])):
    arenas[c["name"].split("-")[0]].append(c)
arenas["all"] = [c for v in list(arenas.values()) for c in v]
once = {"all": Once()}
for sure in (0.5, 0.3, 0.4, 0.65, 0.8):
    for arena, some in reversed(arenas.items()):
        see = once.setdefault(arena, Once())
        if arena != "all" and not see.answers and once["all"].answers:
            start = 0
            for other, clips in arenas.items():
                size = sum(len(c["pictures"]) for c in clips)
                if other == arena:
                    see.answers = once["all"].answers[start : start + size]
                    break
                start += size
        see.at = 0
        r = l.check(see, some, temporal=False, dev=dev, sure=sure)
        keys = ("enemy_recall", "enemy_precision", "ally_recall", "ally_precision")
        print(arena, sure, *(f"{k} {r[k]}" for k in keys), "of", r["enemies"], r["allies"], "sides", r["wrong_side"], "ally in the middle missed", *r["ally_in_the_middle_missed"], flush=True)  # fmt: skip
