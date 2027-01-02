"""Teach the small network which imagined shot pays, from what real shots brought (development only).

    python devtools/hedgewars_player/learn.py g/explore0.jsonl g/simple.jsonl --out net1.json
"""

import argparse
import json

import numpy as np
import torch


def worth(s):  # what a shot really brought: damage and hedgehogs gone, ours count a little more
    gone, own = (int(x) for x in s["gone"].split("/"))
    return float(np.clip(s["hurt"] + 25 * gone - 1.2 * s["own"] - 30 * own, -150, 200))


def read(files):
    X, y, plain, g = [], [], [], []
    for f in files:
        for line in open(f):
            r = json.loads(line)
            for s in r["shots"]:
                X.append(s["f"])
                y.append(worth(s))
                plain.append(s["value"])
                g.append(hash((f, r["seed"])) % 5)
    return np.array(X, np.float32), np.array(y, np.float32), np.array(plain), np.array(g)


def fit(X, y, hidden=24, steps=3000, seed=0):
    torch.manual_seed(seed)
    net = torch.nn.Sequential(torch.nn.Linear(X.shape[1], hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, 1))
    opt = torch.optim.AdamW(net.parameters(), 3e-3, weight_decay=0.1)
    plan = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
    X, y = torch.tensor(X), torch.tensor(y) / 50
    for _ in range(steps):
        i = torch.randint(len(X), (256,))
        loss = torch.nn.functional.mse_loss(net(X[i])[:, 0], y[i])
        opt.zero_grad()
        loss.backward()
        opt.step()
        plan.step()
    return net


def guess(net, X):
    with torch.no_grad():
        return net(torch.tensor(X))[:, 0].numpy() * 50


def table(nets):  # several networks side by side are one wider network whose answers are averaged
    a = np.concatenate([np.c_[n[0].weight.detach().numpy(), n[0].bias.detach().numpy()] for n in nets])
    b = np.concatenate([n[2].weight.detach().numpy()[0] for n in nets]) * 50 / len(nets)
    c = sum(float(n[2].bias) for n in nets) * 50 / len(nets)
    return [[[round(float(v), 5) for v in row] for row in a], [[round(float(v), 5) for v in b] + [round(c, 5)]]]


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("files", nargs="+")
    a.add_argument("--out", required=True)
    o = a.parse_args()
    torch.set_num_threads(1)
    X, y, plain, g = read(o.files)
    new = np.zeros(len(y))
    for k in range(5):  # judge every shot with a network that never saw its game
        new[g == k] = guess(fit(X[g != k], y[g != k]), X[g == k])
    print(f"{len(y)} shots, worth {y.mean():.1f} on average")
    for name, v in (("plain rule", plain), ("network", new)):
        print(f"{name}: right order {np.corrcoef(v, y)[0, 1]:.3f}, wrong by {np.sqrt(np.mean((v - y) ** 2)):.1f}, says {v.mean():.1f}")
    json.dump(table([fit(X, y, seed=s) for s in range(3)]), open(o.out, "w"))
