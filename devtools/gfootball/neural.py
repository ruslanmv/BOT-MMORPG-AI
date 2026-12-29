"""Neural football player (docs/gfootball-neural-task.md): the game's numbers in, one of 19 actions out.

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/neural.py collect --seeds 300-339 --levels easy,medium --out D
    ... train --data D --out net.pt            (stage 1: copy v6)
    ... dagger --net net.pt --seeds 400-419 --data D --out net2.pt   (stage 2)
    ... eval --net net.pt --level medium --seeds 3001-3020
The frozen player for films and the app: ``NeuralAgent(path).act(raw_obs)``.
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duel  # noqa: E402

N_IN, N_ACT = 125, 19
USED = (
    set(range(1, 241))
    | {1001, 1002, 1003, 2001}
    | set(range(5001, 5021))
    | set(range(7001, 7021))
    | set(range(8001, 8021))
)
VALIDATION = set(range(3001, 3041)) | set(range(3101, 3141))


def features(obs: dict) -> np.ndarray:
    from gfootball.env.wrappers import Simple115StateWrapper

    f = Simple115StateWrapper.convert_observation([obs], True)[0]
    return np.concatenate(
        [f, np.asarray(obs["sticky_actions"], dtype=np.float32)]
    ).astype(np.float32)


def make_net():
    import torch.nn as nn

    return nn.Sequential(
        nn.Linear(N_IN, 256),
        nn.ReLU(),
        nn.Linear(256, 256),
        nn.ReLU(),
        nn.Linear(256, N_ACT),
    )


class NeuralAgent:
    """The network alone picks every action (argmax; no rules)."""

    def __init__(self, path: str):
        import torch

        torch.set_num_threads(1)
        self.torch = torch
        self.net = make_net()
        self.net.load_state_dict(torch.load(path, weights_only=True))
        self.net.eval()

    def act(self, obs: dict) -> int:
        with self.torch.no_grad():
            x = self.torch.from_numpy(features(obs)).unsqueeze(0)
            return int(self.net(x).argmax(1).item())


def check_seeds(seeds, allow_validation=False):
    bad = [s for s in seeds if s in USED or (s in VALIDATION and not allow_validation)]
    if bad:
        raise SystemExit(f"seeds {bad[:5]} are not training seeds")


def _play(job):
    """One match. Records (features, v6 action) for every step; the controller is v6 or the network (DAgger)."""
    level, seed, net = job
    import agent_v6
    import gfootball.env as fe

    me = NeuralAgent(net) if net else None
    env = fe.create_environment(env_name=duel.LEVELS[level], representation="raw", render=False,
                                other_config_options={"game_engine_random_seed": seed})  # fmt: skip
    obs, done, X, Y = env.reset(), False, [], []
    while not done:
        o = obs[0]
        teach = agent_v6.act(o)
        X.append(features(o))
        Y.append(teach)
        obs, _r, done, _i = env.step([me.act(o) if me else teach])
    score = obs[0]["score"]
    env.close()
    return (
        np.stack(X),
        np.asarray(Y, dtype=np.int64),
        {"level": level, "seed": seed, "ours": score[0], "theirs": score[1]},
    )


def seeds_of(text: str) -> list[int]:
    lo, hi = (int(v) for v in text.split("-"))
    return list(range(lo, hi + 1))


def collect(levels, seeds, out: Path, net=None, jobs=4) -> list[dict]:
    check_seeds(seeds)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(jobs, maxtasksperchild=10) as pool:
        for X, Y, info in pool.imap_unordered(
            _play, [(lv, s, net) for lv in levels for s in seeds]
        ):
            tag = f"{'dagger' if net else 'teacher'}-{info['level']}-{info['seed']}"
            np.savez_compressed(out / f"{tag}.npz", x=X, y=Y)
            rows.append(info)
    return rows


def load(data: Path):
    xs, ys = [], []
    for f in sorted(data.glob("*.npz")):
        d = np.load(f, allow_pickle=False)
        xs.append(d["x"])
        ys.append(d["y"])
    return np.concatenate(xs), np.concatenate(ys)


def train(data: Path, out: Path, epochs=8, init=None, seed=0, lr=1e-3) -> dict:
    import torch

    torch.manual_seed(seed)
    torch.set_num_threads(4)
    X, Y = load(data)
    net = make_net()
    if init:
        net.load_state_dict(torch.load(init, weights_only=True))
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    Xt, Yt = torch.from_numpy(X), torch.from_numpy(Y)
    n = len(Xt)
    idx = torch.randperm(n)
    hold = idx[
        : n // 20
    ]  # 5 % of steps held out to watch for over-fitting (neighbour steps leak: a rough check only)
    tr = idx[n // 20 :]
    for ep in range(epochs):
        net.train()
        perm = tr[torch.randperm(len(tr))]
        for i in range(0, len(perm), 512):
            b = perm[i : i + 512]
            loss = torch.nn.functional.cross_entropy(net(Xt[b]), Yt[b])
            opt.zero_grad()
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            acc = (net(Xt[hold]).argmax(1) == Yt[hold]).float().mean().item()
        print(
            json.dumps(
                {
                    "epoch": ep,
                    "loss": round(loss.item(), 4),
                    "held_out_agreement": round(acc, 4),
                }
            ),
            flush=True,
        )
    torch.save(net.state_dict(), out)
    return {"steps": n, "agreement": acc}


def _eval(job):
    net, level, seed = job
    return {**duel.play(level, seed, "agent", NeuralAgent(net)), "net": Path(net).name}


def evaluate(net: str, levels, seeds, allow_validation=True, jobs=4) -> list[dict]:
    check_seeds(seeds, allow_validation)
    with Pool(jobs, maxtasksperchild=10) as pool:
        return list(
            pool.imap_unordered(_eval, [(net, lv, s) for lv in levels for s in seeds])
        )


def summary(rows) -> str:
    out = []
    for lv in sorted({r["level"] for r in rows}):
        rr = [r for r in rows if r["level"] == lv]
        w = sum(r["ours"] > r["theirs"] for r in rr)
        d = sum(r["ours"] == r["theirs"] for r in rr)
        out.append(
            f"{lv} {w}-{d}-{len(rr) - w - d} ({sum(r['ours'] for r in rr)}:{sum(r['theirs'] for r in rr)})"
        )
    return ", ".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "train", "dagger", "eval", "final"])
    ap.add_argument(
        "--sha256", help="final: the frozen network's sha256 written in the task doc"
    )
    ap.add_argument("--seeds", default="300-339")
    ap.add_argument("--levels", default="easy,medium")
    ap.add_argument("--data", default=".dev-data/gfb-neural/data")
    ap.add_argument("--net")
    ap.add_argument("--out")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument(
        "--doc",
        default="docs/gfootball-neural-task.md",
        help="final: the task doc with the frozen sha256",
    )
    ap.add_argument("--final-seeds", default="7001-7020")
    ap.add_argument("--init", help="train: start from these weights (fine-tune)")
    ap.add_argument("--lr", type=float, default=1e-3)
    a = ap.parse_args()
    levels, seeds = a.levels.split(","), seeds_of(a.seeds)
    if a.cmd == "collect":
        rows = collect(levels, seeds, Path(a.data))
        print("teacher v6:", summary(rows))
    elif a.cmd == "train":
        print(
            json.dumps(train(Path(a.data), Path(a.out), a.epochs, init=a.init, lr=a.lr))
        )
    elif a.cmd == "dagger":
        rows = collect(levels, seeds, Path(a.data), net=a.net)
        print("network while collecting:", summary(rows))
        print(json.dumps(train(Path(a.data), Path(a.out), a.epochs, init=a.net)))
    elif a.cmd == "final":  # once: the final seeds, all levels, only the frozen network
        import hashlib

        if hashlib.sha256(Path(a.net).read_bytes()).hexdigest() != a.sha256:
            raise SystemExit("this is not the frozen network")
        doc = (Path(__file__).resolve().parents[2] / a.doc).read_text()
        if a.sha256 not in doc:
            raise SystemExit(f"write the frozen sha256 in {a.doc} first")
        with Pool(4, maxtasksperchild=10) as pool:
            rows = list(
                pool.imap_unordered(
                    _eval,
                    [
                        (a.net, lv, s)
                        for lv in ("easy", "medium", "hard")
                        for s in seeds_of(a.final_seeds)
                    ],
                )
            )
        print("FINAL", Path(a.net).name, summary(rows))
        with open(a.out, "a") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
    else:
        rows = evaluate(a.net, levels, seeds)
        print(Path(a.net).name, summary(rows))
        if a.out:
            with open(a.out, "a") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
