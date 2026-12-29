"""Do eyes that also learn the height of the ground see edges better, and carry a new expert? Rule: docs/experts-design.md, "Second test".

    python devtools/outdoor_obstacles/terrain_test.py run --data .dev-data/nav_data/luanti-terrain --seed 0 --out <folder>
    python devtools/outdoor_obstacles/terrain_test.py verdict --runs <folder>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import read  # noqa: E402
from experts_test import Eyes, answers, loss_of  # noqa: E402
from experts_test import pictures as seen_by_experts  # noqa: E402
from way_eyes import WayEyes, folders, limit_for, numbers  # noqa: E402

TRAIN, CHOOSE, TEST = "21201-21224", "21225-21228", "21229-21236"
ASKED = (1, 2, -2, -4)  # metres: so much up or more, so much down or more
BETTER, WALLS, CLOSE, ENOUGH = 0.01, 0.01, 0.02, 100


def high(cell):
    """One place of heights.json -> four answers and whether each is known."""
    if not isinstance(cell, (int, float)):
        return [0.0] * len(ASKED), 0.0
    return [float(cell >= a if a > 0 else cell <= a) for a in ASKED], 1.0


def pictures(data, worlds) -> dict:
    x, y, known = seen_by_experts(data, worlds)
    paths = list(dict.fromkeys(r["path"] for r in read(folders(data, worlds))))
    books = {}
    ground, sure, wet = [], [], []
    for p in map(Path, paths):
        book = books.setdefault(p.parent, None) or json.loads((p.parent / "heights.json").read_text())  # fmt: skip
        books[p.parent] = book
        cells = [[high(c) for c in way] for way in book[p.name]["heights"]]
        ground.append([[c[0] for c in way] for way in cells])
        sure.append([[c[1] for c in way] for way in cells])
        wet.append([float(w) for w in book[p.name]["wet"]])
    return {
        "x": x,
        "y": y,
        "known": known,
        "ground": torch.tensor(ground),  # (N, 9 ways, 8 steps, 4 questions)
        "sure": torch.tensor(sure)[..., None],
        "wet": torch.tensor(wet)[:, None],
        "all": torch.ones(len(x), 3),
    }


def terrain_loss(said, ground, sure):
    s = sure.expand_as(ground)
    heavy = ((s * (1 - ground)).sum((0, 1, 2)) / (s * ground).sum((0, 1, 2)).clamp(min=1)).clamp(1, 10)  # fmt: skip
    each = nn.functional.binary_cross_entropy_with_logits(said, ground * 0.9 + 0.05, weight=1 + ground * (heavy - 1), reduction="none")  # fmt: skip
    return (each * s).sum() / s.sum().clamp(min=1)


def fit(m, d, ask, known, g, terrain=False, body=True, epochs=3, batch=48):
    """``ask``: the (N, experts, 3) answers. ``terrain``: the heights are asked as well. ``body`` False: frozen eyes."""
    extra = None
    if terrain:
        extra = WayEyes().head
        extra[-1] = nn.Linear(64, d["ground"][0].numel())
    heads = list(m.heads.parameters()) + (list(extra.parameters()) if terrain else [])
    groups = [{"params": heads, "lr": 1e-3}]
    if body:
        groups.append({"params": m.body.parameters(), "lr": 2e-4})
    opt, x = torch.optim.AdamW(groups, weight_decay=0.02), d["x"]
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [q["lr"] for q in groups], total_steps=epochs * (len(x) // batch))  # fmt: skip
    for _ in range(epochs):
        m.train()
        if not body:
            m.body.eval()
        for k in torch.randperm(len(x), generator=g)[: len(x) // batch * batch].split(batch):  # fmt: skip
            f = torch.rand(len(k), generator=g) < 0.5
            turn = lambda t: torch.where(f.view(-1, *[1] * (t.dim() - 1)), t.flip(WAY[t.dim()]), t)  # noqa: E731, B023  # fmt: skip
            xx = x[k].float()
            xx[f] = xx[f].flip(3)
            xx = (xx * (0.6 + 0.8 * torch.rand(len(k), 3, 1, 1, generator=g))).clamp(0, 255)  # fmt: skip
            with torch.set_grad_enabled(body):
                seen = m.see(xx)
            said = torch.stack([h(seen) for h in m.heads.values()], 1)
            loss = loss_of(said, turn(ask[k]), turn_known(known[k], f))
            if terrain:
                ground, sure = d["ground"][k], d["sure"][k]
                ground = torch.where(f.view(-1, 1, 1, 1), ground.flip(1), ground)
                sure = torch.where(f.view(-1, 1, 1, 1), sure.flip(1), sure)
                loss = loss + terrain_loss(extra(seen).view_as(ground), ground, sure)
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
    return m


WAY = {3: 2}  # where the three ways are in (N, experts, ways)


def turn_known(known, f):
    return torch.where(f[:, None], known.flip(1), known)


def judge(m, names, which, choose, test) -> dict:
    out = {}
    pc, pt = answers(m, choose["x"]), answers(m, test["x"])
    ask, known = which
    kc, kt = choose[known] > 0, test[known] > 0
    for i, n in enumerate(names):
        limit = limit_for(pc[:, i][kc].numpy(), choose[ask][:, i][kc].numpy())
        out[n] = numbers(pt[:, i][kt].numpy(), test[ask][:, i][kt].numpy(), limit)
    return out


def run(a) -> None:
    train, choose, test = (pictures(a.data, w) for w in (a.train, a.choose, a.test))
    print(json.dumps({"pictures": [len(s["x"]) for s in (train, choose, test)], "water ways": int(train["wet"].sum())}), flush=True)  # fmt: skip
    r, t = {"seed": a.seed}, time.time()
    fresh = lambda: (torch.manual_seed(a.seed), torch.Generator().manual_seed(a.seed))[1]  # noqa: E731  # fmt: skip

    def note(name, value):
        r[name] = value
        print(json.dumps({name: value, "s": round(time.time() - t)}), flush=True)

    for name in ("plain", "terrain"):
        g = fresh()
        m = fit(Eyes(["wall", "edge"]), train, train["y"], train["known"], g, terrain=name == "terrain")  # fmt: skip
        note(name, judge(m, ["wall", "edge"], ("y", "known"), choose, test))
        g = fresh()
        late = Eyes(["water"])
        late.body.load_state_dict(m.body.state_dict())
        late = fit(late, train, train["wet"], train["all"], g, body=False)
        note(f"water on {name}", judge(late, ["water"], ("wet", "all"), choose, test))
    g = fresh()
    own = fit(Eyes(["water"]), train, train["wet"], train["all"], g)
    note("water alone", judge(own, ["water"], ("wet", "all"), choose, test))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.seed}.json").write_text(json.dumps(r))


def verdict(runs) -> dict:
    each = lambda a, b: np.array([r[a][b]["auc"] for r in runs])  # noqa: E731
    gain = each("terrain", "edge") - each("plain", "edge")
    walls = each("terrain", "wall") - each("plain", "wall")
    behind = each("water alone", "water") - each("water on terrain", "water")
    plain = each("water alone", "water") - each("water on plain", "water")
    water = min(r["water alone"]["water"]["not_open"] for r in runs)
    return {
        "seeds": len(runs),
        "edge gain": [round(float(v), 4) for v in gain],
        "wall gain": round(float(walls.mean()), 4),
        "water behind on terrain eyes": round(float(behind.mean()), 4),
        "water behind on plain eyes": round(float(plain.mean()), 4),
        "terrain helps": bool(len(runs) == 3 and gain.mean() >= BETTER and (gain > 0).all() and walls.mean() >= -WALLS),  # fmt: skip
        "adding later works": bool(len(runs) == 3 and behind.mean() <= CLOSE) if water >= ENOUGH else f"no verdict, only {water} water ways",  # fmt: skip
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    s = p.add_subparsers(dest="what", required=True)
    q = s.add_parser("run")
    q.add_argument("--data", required=True)
    q.add_argument("--seed", type=int, required=True)
    q.add_argument("--out", required=True)
    q.add_argument("--train", default=TRAIN)
    q.add_argument("--choose", default=CHOOSE)
    q.add_argument("--test", default=TEST)
    q = s.add_parser("verdict")
    q.add_argument("--runs", required=True)
    a = p.parse_args()
    if a.what == "run":
        return run(a)
    runs = [json.loads(f.read_text()) for f in sorted(Path(a.runs).glob("*.json"))]
    print(json.dumps(verdict(runs), indent=1))


if __name__ == "__main__":
    main()
