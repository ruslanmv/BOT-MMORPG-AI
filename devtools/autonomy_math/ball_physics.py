"""Does built-in physics need less data? Question 4 of docs/autonomy-math-results/README.md.

    python ball_physics.py TRACES --out docs/autonomy-math-results/ball.json
TRACES holds one jsonl per match (ai-video-studio tools/football_record.py trace, seeds 701-712). Needs torch.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

HX, HY, AHEAD = 54.0, 83.0, 10  # metres per unit, steps of 0.1 s


def load(folder: Path, seeds: range) -> tuple:
    x, y = [], []
    for s in seeds:
        r = [json.loads(q) for q in (folder / f"{s}.jsonl").read_text().splitlines()]
        for n in range(1, len(r) - AHEAD, 5):
            w = r[n - 1 : n + AHEAD + 1]
            if any(q["mode"] for q in w) or w[0]["score"] != w[-1]["score"]:
                continue  # only open play
            a, b = r[n - 1], r[n]

            def flat(q):
                return np.array([q["ball"][:2], *q["l"], *q["r"]]) * [HX, HY]

            here, speed = flat(b), (flat(b) - flat(a)) * 10
            own = [float(b["own"] == 0), float(b["own"] == 1), b["ball"][2]]
            x.append(np.concatenate([here.ravel(), speed.ravel(), own]))
            y.append(np.array(r[n + AHEAD]["ball"][:2]) * [HX, HY])
    return np.array(x), np.array(y)


def mirror(x: np.ndarray, y: np.ndarray) -> tuple:
    m, k = x.copy(), (x.shape[1] - 3) // 2
    m[:, 1 : 2 * k : 2] *= -1  # y of every place and speed
    return m, y * [1, -1]


def law(x: np.ndarray, friction: float) -> np.ndarray:
    k = (x.shape[1] - 3) // 2
    return x[:, :2] + x[:, k : k + 2] * friction


def fit_friction(x: np.ndarray, y: np.ndarray) -> float:
    k = (x.shape[1] - 3) // 2
    v, d = x[:, k : k + 2].ravel(), (y - x[:, :2]).ravel()
    return float(v @ d / max(v @ v, 1e-9))


def train(x: np.ndarray, y: np.ndarray, seed: int):
    torch.manual_seed(seed)
    mean, std = x.mean(0), x.std(0) + 1e-3
    ym, ys = y.mean(0), y.std(0) + 1e-3
    net = torch.nn.Sequential(torch.nn.Linear(x.shape[1], 64), torch.nn.ReLU(), torch.nn.Linear(64, 64), torch.nn.ReLU(), torch.nn.Linear(64, 2))
    n = len(x)
    order = np.random.default_rng(seed).permutation(n)
    val, tr = order[: max(8, n // 5)], order[max(8, n // 5) :]  # early stopping, so that no size overfits more than it must
    a, b = torch.tensor((x - mean) / std, dtype=torch.float32), torch.tensor((y - ym) / ys, dtype=torch.float32)
    opt, best, keep = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=1e-2), 1e9, None
    for step in range(1500):
        i = tr[np.random.default_rng((seed, step)).integers(0, len(tr), min(256, len(tr)))]
        loss = ((net(a[i]) - b[i]) ** 2).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
        if step % 25 == 24:
            with torch.no_grad():
                v = float(((net(a[val]) - b[val]) ** 2).mean())
            if v < best:
                best, keep = v, {k: t.clone() for k, t in net.state_dict().items()}
    net.load_state_dict(keep)

    def use(q):
        with torch.no_grad():
            return net(torch.tensor((q - mean) / std, dtype=torch.float32)).numpy() * ys + ym

    return use


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("traces", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    torch.set_num_threads(1)
    x, y = load(a.traces, range(701, 709))
    qx, qy = load(a.traces, range(709, 713))
    print(len(x), "training examples,", len(qx), "exam examples")

    def error(p):
        return float(np.hypot(*(p - qy).T).mean())

    out = {"train": len(x), "exam": len(qx), "stay": error(qx[:, :2]), "sizes": {}}
    for n in [s for s in (50, 100, 200, 500, 1000, 3000) if s <= len(x)]:
        got = {k: [] for k in ("law", "all", "rest", "mirror", "rest+mirror")}
        for d in range(5):
            i = np.random.default_rng(100 * n + d).choice(len(x), n, replace=False)
            f = fit_friction(x[i], y[i])
            mx, my = mirror(x[i], y[i])
            bx, by = np.concatenate([x[i], mx]), np.concatenate([y[i], my])
            got["law"].append(error(law(qx, f)))
            got["all"].append(error(train(x[i], y[i], d)(qx)))
            got["rest"].append(error(law(qx, f) + train(x[i], y[i] - law(x[i], f), d)(qx)))
            got["mirror"].append(error(train(bx, by, d)(qx)))
            got["rest+mirror"].append(error(law(qx, f) + train(bx, by - law(bx, f), d)(qx)))
        out["sizes"][n] = {k: [round(float(np.mean(v)), 3), round(float(np.std(v)), 3)] for k, v in got.items()}
        print(n, out["sizes"][n], flush=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
