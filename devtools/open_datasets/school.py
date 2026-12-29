"""School for the way eyes: learn from people's recordings where they turn next and when they jump (PLAN.md, step A).

    python devtools/open_datasets/school.py --data .dev-data/open_datasets/basalt-cave --out <folder>/body.pt

Only pictures in which the person walks are used. Every fifth player is kept apart and shows whether anything was learned. The result
is the picture network alone ("body"), a start for outdoor_obstacles/way_eyes.py train --body.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_obstacles"))
from way_eyes import H, W, WayEyes, varied  # noqa: E402

TURN = 12.0  # degrees in the next second; less is straight on
JUMP = 0.1  # share of the next second


def apart(player: str) -> bool:
    return int(hashlib.sha256(player.encode()).hexdigest(), 16) % 5 == 0


def read(data) -> list:
    out = []
    for f in sorted(Path(data).glob("*/rows.jsonl")):
        for line in f.read_text().splitlines():
            r = json.loads(line)
            if r["walk"] >= 0.5:
                out.append({**r, "path": str(f.parent / r["picture"])})
    return out


def answers(rows) -> tuple:
    turn = [0 if r["turn"] < -TURN else 2 if r["turn"] > TURN else 1 for r in rows]
    return torch.tensor(turn), torch.tensor([float(r["jump"] >= JUMP) for r in rows])


def pictures(rows):
    x = np.zeros((len(rows), 3, H, W), np.uint8)
    for i, r in enumerate(rows):
        im = cv2.resize(cv2.imread(r["path"]), (W, H), interpolation=cv2.INTER_AREA)
        x[i] = im[..., ::-1].transpose(2, 0, 1)
    return torch.from_numpy(x)


def balanced(said, true, kinds: int) -> float:
    """Mean over the kinds of how many of each were right: always the same answer gives 1 / kinds."""
    hit = [float((said[true == k] == k).float().mean()) for k in range(kinds) if (true == k).any()]  # fmt: skip
    return sum(hit) / len(hit)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    g = torch.Generator().manual_seed(a.seed)
    rows = read(a.data)
    learn = [r for r in rows if not apart(r["player"])]
    check = [r for r in rows if apart(r["player"])]
    if not learn or not check:
        raise SystemExit("needs recordings of players on both sides")
    x, (turn, jump) = pictures(learn), answers(learn)
    cx, (ct, cj) = pictures(check), answers(check)
    count = torch.bincount(turn, minlength=3).float()
    print(json.dumps({"learn": len(learn), "check": len(check), "turns": count.tolist(), "jump": round(float(jump.mean()), 3)}), flush=True)  # fmt: skip
    m = WayEyes(pretrained=True)
    m.head[-1] = nn.Linear(64, 4)  # left, straight, right; jump
    heavy = (count.sum() / 3 / count.clamp(min=1)).clamp(max=5)
    jh = float(((1 - jump).sum() / jump.sum().clamp(min=1)).clamp(max=5))
    groups = [{"params": m.body.parameters(), "lr": a.lr / 5}, {"params": m.head.parameters(), "lr": a.lr}]  # fmt: skip
    steps = a.epochs * (len(x) // a.batch)
    opt = torch.optim.AdamW(groups, weight_decay=0.02)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [a.lr / 5, a.lr], total_steps=steps)
    best, out = -1.0, Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    for e in range(a.epochs):
        m.train()
        t, order = time.time(), torch.randperm(len(x), generator=g)
        for i in range(len(x) // a.batch):
            k = order[i * a.batch : (i + 1) * a.batch]
            xx, tt = varied(x[k], turn[k], g)  # mirrored: left is right
            s = m(xx)
            loss = nn.functional.cross_entropy(s[:, :3], tt, weight=heavy, label_smoothing=0.1)  # fmt: skip
            loss = loss + 0.5 * nn.functional.binary_cross_entropy_with_logits(s[:, 3], jump[k], pos_weight=torch.tensor(jh))  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
        m.eval()
        with torch.no_grad():
            s = torch.cat([m(cx[i : i + 64]) for i in range(0, len(cx), 64)])
        n = {"turn_right": round(balanced(s[:, :3].argmax(1), ct, 3), 3), "turn_blind": 0.333,
             "jump_right": round(balanced((s[:, 3] > 0).long(), cj.long(), 2), 3), "jump_blind": 0.5}  # fmt: skip
        print(json.dumps({"epoch": e, **n, "s": round(time.time() - t)}), flush=True)
        if n["turn_right"] + n["jump_right"] > best:
            best = n["turn_right"] + n["jump_right"]
            torch.save({"body": m.body.state_dict(), "check": n, "data": str(a.data), "settings": vars(a)}, out)  # fmt: skip


if __name__ == "__main__":
    main()
