"""Stage 3 of docs/gfootball-neural-task.md: PPO practice starting from a copied network (CPU, 4 matches at a time).

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/ppo.py --init stage2.pt --level easy --iters 20 --out stage3.pt
Reward: the game's own goals (+1 / -1) plus its "checkpoints" shaping (small reward for carrying the ball forward).
Training seeds only (10000-99999). Every 5 iterations a checkpoint is saved next to --out.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duel  # noqa: E402
import neural  # noqa: E402


def make_value():
    import torch.nn as nn

    return nn.Sequential(
        nn.Linear(neural.N_IN, 256),
        nn.ReLU(),
        nn.Linear(256, 256),
        nn.ReLU(),
        nn.Linear(256, 1),
    )


def rollout(job):
    """One match with actions sampled from the policy. Returns features, actions, log-probs, rewards, score."""
    state, level, seed = job
    import gfootball.env as fe
    import torch

    torch.set_num_threads(1)
    net = neural.make_net()
    net.load_state_dict(state)
    env = fe.create_environment(env_name=duel.LEVELS[level], representation="raw", rewards="scoring,checkpoints",
                                render=False, other_config_options={"game_engine_random_seed": seed})  # fmt: skip
    obs, done = env.reset(), False
    X, A, L, R = [], [], [], []
    g = torch.Generator().manual_seed(seed)
    while not done:
        x = neural.features(obs[0])
        with torch.no_grad():
            logits = net(torch.from_numpy(x).unsqueeze(0))[0]
            p = torch.softmax(logits, 0)
            a = int(torch.multinomial(p, 1, generator=g).item())
        obs, r, done, _i = env.step([a])
        X.append(x)
        A.append(a)
        L.append(float(torch.log(p[a])))
        R.append(float(np.sum(r)))
    s = obs[0]["score"]
    env.close()
    return (
        np.stack(X),
        np.asarray(A),
        np.asarray(L, np.float32),
        np.asarray(R, np.float32),
        (int(s[0]), int(s[1])),
    )


def gae(rew, val, gamma=0.993, lam=0.95):
    adv, last = np.zeros_like(rew), 0.0
    for t in reversed(range(len(rew))):
        nxt = val[t + 1] if t + 1 < len(val) else 0.0
        delta = rew[t] + gamma * nxt - val[t]
        last = delta + gamma * lam * last
        adv[t] = last
    return adv, adv + val


def main() -> None:
    import torch

    ap = argparse.ArgumentParser()
    ap.add_argument("--init", required=True)
    ap.add_argument(
        "--level", default="easy", help="one level, or a comma list used in turn"
    )
    ap.add_argument("--iters", type=int, default=20)
    ap.add_argument(
        "--matches", type=int, default=4, help="matches per iteration (one per core)"
    )
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--clip", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    torch.set_num_threads(4)
    rng = random.Random(a.seed)
    pol, val = neural.make_net(), make_value()
    pol.load_state_dict(torch.load(a.init, weights_only=True))
    opt = torch.optim.Adam(list(pol.parameters()) + list(val.parameters()), lr=a.lr)
    levels = a.level.split(",")
    out = Path(a.out)
    with Pool(min(4, a.matches), maxtasksperchild=4) as pool:
        for it in range(a.iters):
            t0 = time.time()
            level = levels[it % len(levels)]
            state = {k: v.clone() for k, v in pol.state_dict().items()}
            jobs = [
                (state, level, rng.randrange(10000, 100000)) for _ in range(a.matches)
            ]
            res = pool.map(rollout, jobs)
            X = torch.from_numpy(np.concatenate([r[0] for r in res]))
            A = torch.from_numpy(np.concatenate([r[1] for r in res]))
            L0 = torch.from_numpy(np.concatenate([r[2] for r in res]))
            with torch.no_grad():
                advs, rets = [], []
                for r in res:
                    v = val(torch.from_numpy(r[0])).squeeze(1).numpy()
                    ad, rt = gae(r[3], v)
                    advs.append(ad)
                    rets.append(rt)
            ADV = torch.from_numpy(np.concatenate(advs))
            ADV = (ADV - ADV.mean()) / (ADV.std() + 1e-8)
            RET = torch.from_numpy(np.concatenate(rets))
            for _epoch in range(3):
                perm = torch.randperm(len(X))
                for i in range(0, len(X), 1024):
                    b = perm[i : i + 1024]
                    logp = torch.log_softmax(pol(X[b]), 1)
                    lp = logp.gather(1, A[b].unsqueeze(1)).squeeze(1)
                    ratio = torch.exp(lp - L0[b])
                    pl = -torch.min(
                        ratio * ADV[b],
                        torch.clamp(ratio, 1 - a.clip, 1 + a.clip) * ADV[b],
                    ).mean()
                    vl = ((val(X[b]).squeeze(1) - RET[b]) ** 2).mean()
                    ent = -(logp.exp() * logp).sum(1).mean()
                    loss = pl + 0.5 * vl - 0.003 * ent
                    opt.zero_grad()
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(
                        list(pol.parameters()) + list(val.parameters()), 0.5
                    )
                    opt.step()
            scores = [r[4] for r in res]
            print(json.dumps({"iter": it, "level": level, "goals": f"{sum(s[0] for s in scores)}:{sum(s[1] for s in scores)}",
                              "won": sum(s[0] > s[1] for s in scores), "seconds": round(time.time() - t0)}), flush=True)  # fmt: skip
            if (it + 1) % 5 == 0 or it + 1 == a.iters:
                torch.save(
                    pol.state_dict(),
                    out.with_name(f"{out.stem}-it{it + 1}{out.suffix}"),
                )
    torch.save(pol.state_dict(), out)


if __name__ == "__main__":
    main()
