"""Tactic chooser (docs/gfootball-tactic-chooser-task.md): a network predicts the value of v6's five settings; v6 plays.

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/tactic.py collect --level medium --seed 20300 \
    --engine .dev-data/sims/gfb-dice/_gameplayfootball.so --data .dev-data/gfb-tactic/data      (one match)
... train --data .dev-data/gfb-tactic/data --out chooser.pt
... eval --net chooser.pt --margin 0.1 --levels medium,hard --seeds 3141-3160 --out val.jsonl
The frozen player: ``Chooser(path, margin).act(raw_obs)``.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duel  # noqa: E402
import neural  # noqa: E402

EVERY, HORIZON, N_DICE, MOMENT_EVERY = 15, 60, 8, 30
TRAIN = range(20300, 22000)


def make_net():
    import torch.nn as nn

    return nn.Sequential(
        nn.Linear(neural.N_IN, 128),
        nn.ReLU(),
        nn.Linear(128, 128),
        nn.ReLU(),
        nn.Linear(128, 10),
    )


def collect(level: str, seed: int, engine: str, data: Path) -> dict:
    import football_lab as fl

    if seed not in TRAIN:
        raise SystemExit("training seeds are 20300-21999")
    fl.use_engine(engine)
    env, sim, player, rng = (
        fl.make(level, seed),
        fl.make(level, seed),
        fl.Player(),
        random.Random(seed * 13 + 5),
    )
    sim.reset()
    obs, done, n, X, V, B = env.reset(), False, 0, [], [], []
    while not done:
        o = obs[0]
        if n % MOMENT_EVERY == 0 and o["game_mode"] == 0:
            state, mine = env.get_state(), o["ball_owned_team"] == 0
            opts = fl.WITH_BALL if mine else fl.WITHOUT
            dice = [str(rng.randrange(1, 2**31)) for _ in range(N_DICE)]
            V.append(
                [
                    statistics.mean(
                        fl.trial(sim, state, player, c, EVERY, HORIZON, d) for d in dice
                    )
                    for c in opts
                ]
            )
            X.append(neural.features(o))
            B.append(mine)
        obs, _r, done, _i = env.step([player.act(o)])
        n += 1
    data.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        data / f"{level}-{seed}.npz",
        x=np.stack(X),
        v=np.asarray(V, np.float32),
        b=np.asarray(B),
    )
    return {"level": level, "seed": seed, "moments": len(X)}


def load(data: Path):
    xs, vs, bs = [], [], []
    for f in sorted(data.glob("*.npz")):
        d = np.load(f, allow_pickle=False)
        xs.append(d["x"]), vs.append(d["v"]), bs.append(d["b"])
    return np.concatenate(xs), np.concatenate(vs), np.concatenate(bs)


def train(data: Path, out: Path, epochs=60, seed=0) -> dict:
    """Targets: value of each setting minus the default's (so 'same as default' = 0). Head 0-4 with ball, 5-9 without."""
    import torch

    torch.manual_seed(seed)
    X, V, B = load(data)
    rel = V - V[:, :1]
    Xt, Rt, Bt = (
        torch.from_numpy(X),
        torch.from_numpy(rel),
        torch.from_numpy(B.astype(np.int64)),
    )
    n = len(Xt)
    idx = torch.randperm(n)
    hold, tr = idx[: n // 10], idx[n // 10 :]
    net = make_net()
    opt = torch.optim.Adam(net.parameters(), lr=1e-3, weight_decay=1e-4)

    def pred(xb, bb):
        y = net(xb)
        return torch.where(bb.unsqueeze(1) == 1, y[:, :5], y[:, 5:])

    for ep in range(epochs):
        net.train()
        for i in range(0, len(tr), 256):
            b = tr[torch.randperm(len(tr))[:256]]
            loss = ((pred(Xt[b], Bt[b]) - Rt[b]) ** 2).mean()
            opt.zero_grad(), loss.backward(), opt.step()
    net.eval()
    with torch.no_grad():
        p = pred(Xt[hold], Bt[hold])
        r = Rt[hold]
        pick = p.argmax(1)
        gain = (
            r.gather(1, pick.unsqueeze(1)).squeeze(1).mean().item()
        )  # value of the predicted best (held-out moments)
        oracle = r.max(1).values.mean().item()
    torch.save(net.state_dict(), out)
    return {
        "moments": n,
        "held_out_gain_of_choice": round(gain, 3),
        "held_out_best_possible": round(oracle, 3),
    }


class Chooser:
    """Every 15 steps: switch from v6's default only if the best predicted setting is `margin` above it."""

    def __init__(self, path: str, margin: float):
        import football_lab as fl
        import torch

        torch.set_num_threads(1)
        self.torch, self.fl, self.margin = torch, fl, margin
        self.net = make_net()
        self.net.load_state_dict(torch.load(path, weights_only=True))
        self.net.eval()
        self.player, self.change, self.n, self.left = fl.Player(), None, 0, None

    def act(self, obs: dict) -> int:
        if self.left is None or obs["steps_left"] > self.left:
            self.n, self.change = 0, None  # a new match
        self.left = obs["steps_left"]
        if self.n % EVERY == 0:
            mine = obs["ball_owned_team"] == 0
            with self.torch.no_grad():
                y = self.net(self.torch.from_numpy(neural.features(obs)).unsqueeze(0))[
                    0
                ]
            v = (y[:5] if mine else y[5:]).tolist()
            v[0] = 0.0
            best = max(range(5), key=v.__getitem__)
            opts = self.fl.WITH_BALL if mine else self.fl.WITHOUT
            self.change = opts[best] if v[best] > self.margin else None
        self.n += 1
        return self.player.act(obs, self.change)


def _eval(job):
    net, margin, level, seed = job
    return {
        **duel.play(level, seed, "agent", Chooser(net, margin)),
        "net": Path(net).name,
        "margin": margin,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "train", "eval"])
    ap.add_argument("--level", default="medium")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--engine")
    ap.add_argument("--data", default=".dev-data/gfb-tactic/data")
    ap.add_argument("--net")
    ap.add_argument("--out")
    ap.add_argument("--margin", type=float, default=0.1)
    ap.add_argument("--levels", default="medium,hard")
    ap.add_argument("--seeds")
    a = ap.parse_args()
    if a.cmd == "collect":
        print(json.dumps(collect(a.level, a.seed, a.engine, Path(a.data))))
    elif a.cmd == "train":
        print(json.dumps(train(Path(a.data), Path(a.out))))
    else:
        lo, hi = (int(v) for v in a.seeds.split("-"))
        if any(s in neural.USED for s in range(lo, hi + 1)):
            raise SystemExit("those seeds are kept for finals")
        with Pool(4, maxtasksperchild=10) as pool:
            rows = list(
                pool.imap_unordered(
                    _eval,
                    [
                        (a.net, a.margin, lv, s)
                        for lv in a.levels.split(",")
                        for s in range(lo, hi + 1)
                    ],
                )
            )
        print(Path(a.net).name, a.margin, neural.summary(rows))
        if a.out:
            with open(a.out, "a") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
