"""Hedgewars bazooka student (docs/hedgewars-bazooka-task.md), development only.

    python3 hw_student.py train --data teach.jsonl --out student.pt
    python3 hw_student.py judge --model student.pt --test test.jsonl --winds=-50,0,50

The student sees only (dx, dy, wind) and picks one of the 162 grid shots. Training targets are
spread over every grid shot that hit (the teacher's grid), so the network learns where hits are.
The test file holds the full grid at each test wind and at wind 0, so every method is scored on
the very same recorded shots.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

import hw_shots as hs

CELLS = [(a, p) for a in hs.ANGLES for p in hs.POWERS]
INDEX = {c: i for i, c in enumerate(CELLS)}


def features(dx, dy, wind):
    return [dx / 1000.0, dy / 1000.0, wind / 100.0]


def by_wind(sc):
    out = {}
    for s in sc["shots"]:
        out.setdefault(s["wind"], {})[(s["angle"], round(s["power"], 2))] = s
    return out


def training_rows(path):
    rows = []
    for line in open(path):
        sc = json.loads(line)
        for w, grid in by_wind(sc).items():
            hits = [INDEX[c] for c, s in grid.items() if s["hit"] and c in INDEX]
            if hits:
                rows.append((features(sc["dx"], sc["dy"], w), hits))
    return rows


def train(path, out, epochs=400, seed=0):
    import torch

    torch.manual_seed(seed)
    random.seed(seed)
    rows = training_rows(path)
    x = torch.tensor([r[0] for r in rows], dtype=torch.float32)
    y = torch.zeros(len(rows), len(CELLS))
    for i, (_, hits) in enumerate(rows):
        y[i, hits] = 1.0 / len(hits)
    net = torch.nn.Sequential(torch.nn.Linear(3, 128), torch.nn.ReLU(), torch.nn.Linear(128, 128),
                              torch.nn.ReLU(), torch.nn.Linear(128, len(CELLS)))  # fmt: skip
    opt = torch.optim.Adam(net.parameters(), lr=3e-3, weight_decay=1e-4)
    for _ in range(epochs):
        opt.zero_grad()
        loss = -(y * torch.log_softmax(net(x), dim=1)).sum(dim=1).mean()
        loss.backward()
        opt.step()
    torch.save({"state_dict": net.state_dict(), "cells": CELLS, "rows": len(rows)}, out)
    return {"rows": len(rows), "final_loss": round(float(loss), 4)}


def load(model_path):
    import torch

    ck = torch.load(model_path, weights_only=True)
    net = torch.nn.Sequential(torch.nn.Linear(3, 128), torch.nn.ReLU(), torch.nn.Linear(128, 128),
                              torch.nn.ReLU(), torch.nn.Linear(128, len(CELLS)))  # fmt: skip
    net.load_state_dict(ck["state_dict"])
    net.eval()

    def pick(dx, dy, wind):
        with torch.no_grad():
            return CELLS[int(net(torch.tensor([features(dx, dy, wind)])).argmax())]

    return pick


def judge(model_path, test_path, winds):
    pick = load(model_path)
    n = s_hit = nw_hit = 0
    rnd = 0.0
    for line in open(test_path):
        sc = json.loads(line)
        g = by_wind(sc)
        calm = g.get(0, {})
        best_calm = min(calm.items(), key=lambda kv: kv[1]["dist"])[0] if calm else None
        for w in winds:
            grid = g.get(w)
            if not grid or not any(s["hit"] for s in grid.values()):
                continue  # not hittable even for the teacher
            n += 1
            c = pick(sc["dx"], sc["dy"], w)
            s_hit += bool(grid.get(c, {}).get("hit"))
            nw_hit += bool(best_calm and grid.get(best_calm, {}).get("hit"))
            rnd += sum(s["hit"] for s in grid.values()) / len(grid)
    res = {"hittable": n, "student": round(s_hit / n, 3), "no_wind": round(nw_hit / n, 3),
           "random": round(rnd / n, 3), "teacher": 1.0}  # fmt: skip
    res["pass"] = (
        res["student"] >= res["random"] + 0.25
        and res["student"] >= res["no_wind"] + 0.05
    )
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--data", required=True)
    t.add_argument("--out", required=True)
    j = sub.add_parser("judge")
    j.add_argument("--model", required=True)
    j.add_argument("--test", required=True)
    j.add_argument("--winds", default="-50,0,50")
    a = ap.parse_args()
    if a.cmd == "train":
        r = train(a.data, a.out)
        r["sha256"] = hashlib.sha256(Path(a.out).read_bytes()).hexdigest()[:16]
        print(json.dumps(r))
    else:
        print(
            json.dumps(
                judge(a.model, a.test, [int(w) for w in a.winds.split(",")]), indent=1
            )
        )


if __name__ == "__main__":
    main()
