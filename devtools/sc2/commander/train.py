"""Train the Commander by imitation (docs/sc2-commander-design.md, S0 → model v0).

Reads the decision logs written by play.py (*.decisions.jsonl.gz: one game per file, a decision every 4 game-s),
learns the teacher's four decisions (cross-entropy per head) and the chance to win (the value head, from each
game's result). Validation is split BY GAME (never by decision), so a game is either all train or all check.
Runs on CPU (sandbox) or CUDA (the owner's PC). Saves with model.save (sha256 manifest).

    .dev-data/sims/venv-sc2/bin/python devtools/sc2/commander/train.py --data DIR [DIR ...] --out .dev-data/sc2/commander/v0
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import decisions as D  # noqa: E402
import features as F  # noqa: E402

MAX_LEN = 400  # decisions per game kept (400 x 4 s = 26 game-minutes)


def load_games(dirs, only_won: bool = False) -> list:
    """Every logged game as arrays: scalars [T, S], planes [T, P, 32, 32], targets {head: [T]}, won (0/1)."""
    games = []
    for d in dirs:
        for f in sorted(Path(d).rglob("*.decisions.jsonl.gz")):
            rows = [json.loads(line) for line in gzip.open(f, "rt") if line.strip()]
            if len(rows) < 5 or (only_won and not rows[0].get("won", False)):
                continue
            rows = rows[:MAX_LEN]
            enc = [F.encode(r["snap"]) for r in rows]
            ix = [D.Decision(**r["decision"]).indices() for r in rows]
            games.append({
                "name": f.name, "scalars": np.stack([e[0] for e in enc]), "planes": np.stack([e[1] for e in enc]),
                "targets": {h: np.array([i[h] for i in ix], np.int64) for h in D.HEADS},
                "won": float(rows[0].get("won", False)),
            })  # fmt: skip
    return games


def split(games, frac: float, seed: int):
    g = games[:]
    random.Random(seed).shuffle(g)
    n = max(1, int(len(g) * frac))
    return g[n:], g[:n]


def evaluate(net, games, device):
    import torch

    net.eval()
    correct = {h: 0 for h in D.HEADS}
    total, win_ok = 0, 0
    with torch.no_grad():
        for g in games:
            s = torch.from_numpy(g["scalars"])[None].to(device)
            p = torch.from_numpy(g["planes"])[None].to(device)
            logits, value, _ = net(s, p)
            for h in D.HEADS:
                correct[h] += int(
                    (logits[h][0].argmax(-1).cpu().numpy() == g["targets"][h]).sum()
                )
            total += len(g["targets"]["macro"])
            win_ok += int((float(torch.sigmoid(value[0, -1])) > 0.5) == bool(g["won"]))
    return {h: round(c / max(1, total), 4) for h, c in correct.items()} | {
        "win_prediction_at_end": round(win_ok / max(1, len(games)), 4),
        "games": len(games),
        "decisions": total,
    }


def main(argv=None) -> int:
    import torch

    import model as M

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--check", type=float, default=0.15, help="share of GAMES held out")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument(
        "--only-won",
        action="store_true",
        help="learn only from won games (self-imitation)",
    )
    ap.add_argument(
        "--init",
        help="start from this Commander folder (fine-tune) instead of random weights",
    )
    a = ap.parse_args(argv)
    torch.manual_seed(a.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    games = load_games(a.data, a.only_won)
    if len(games) < 4:
        raise SystemExit(f"only {len(games)} usable games")
    train, check = split(games, a.check, a.seed)
    net = (M.load(Path(a.init))[0] if a.init else M.Commander()).to(device)
    opt = torch.optim.Adam(net.parameters(), lr=a.lr)
    ce = torch.nn.CrossEntropyLoss()
    bce = torch.nn.BCEWithLogitsLoss()
    t0, best, best_state = time.time(), -1.0, None
    for epoch in range(1, a.epochs + 1):
        net.train()
        random.Random(a.seed + epoch).shuffle(train)
        total = 0.0
        for (
            g
        ) in train:  # one game = one sequence (the GRU sees the whole game in order)
            s = torch.from_numpy(g["scalars"])[None].to(device)
            p = torch.from_numpy(g["planes"])[None].to(device)
            logits, value, _ = net(s, p)
            loss = sum(
                ce(logits[h][0], torch.from_numpy(g["targets"][h]).to(device))
                for h in D.HEADS
            )
            loss = loss + 0.5 * bce(value[0], torch.full_like(value[0], g["won"]))
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            total += float(loss)
        ev = evaluate(net, check, device)
        score = sum(ev[h] for h in D.HEADS) / len(D.HEADS)
        print(
            json.dumps({"epoch": epoch, "loss": round(total / len(train), 4), **ev}),
            flush=True,
        )
        if score > best:
            best, best_state = (
                score,
                {k: v.detach().cpu().clone() for k, v in net.state_dict().items()},
            )
    net.load_state_dict(best_state)
    net = net.cpu()
    final = evaluate(net, check, "cpu")
    man = M.save(net, Path(a.out), {
        "model_id": f"sc2-commander-{Path(a.out).name}", "trained": ("self-imitation of won games, fine-tuned from " + a.init) if a.init else "imitation of the Skyfleet teacher variants", "only_won": a.only_won,
        "games": {"train": len(train), "check": len(check)}, "check_accuracy": final, "epochs": a.epochs,
        "device": device, "seconds": round(time.time() - t0, 1), "data": [str(d) for d in a.data],
    })  # fmt: skip
    print(
        json.dumps(
            {
                "saved": str(a.out),
                "weights_sha256": man["weights_sha256"][:16],
                "check": final,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
