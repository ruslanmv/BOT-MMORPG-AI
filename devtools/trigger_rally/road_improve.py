"""The neural driver learns from its own look-ahead.

On practice roads the driver drives by itself. At every moment the physics program tries small
changes of its next move, lets the same network drive on for some seconds, and keeps the best
change. The network then learns these better moves, and the next round starts from there.
The finished driver is only the network: it never gets the look-ahead.

    python -m devtools.trigger_rally.road_improve IN.npz OUT.npz ROUNDS
"""

import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .fetch import ROOT
from .road_drive import drive, line
from .road_practice import keys, road
from .road_rl import FLIP, HIDDEN, INPUTS, RADIUS, grown, layers_of, measure, net_file, pedals, sense, think

HELP = 25.0  # metres: if its own move is this much worse, the look-ahead takes over for a moment


def lesson(job):
    """One practice lap: what it saw, the better move, and how much better that was."""
    flat, car, key, turn_noise, seed = job
    rd, rows, rng = road(key), [], np.random.default_rng(seed)
    notes, layers = net_file(rd, flat, f"learn{seed}"), layers_of(flat, 2)
    mind = dict(last=np.zeros(2), gate=0, push=0.0, helped=0)
    goals = np.array(rd.info["goals"], float)

    def policy(rd, i, s):
        g = mind["gate"]
        mind["gate"] = g = g + int(g < len(goals) and np.hypot(*(goals[g] - s[:2])) < RADIUS)
        x = sense(rd, i, s, mind["last"], g)
        better, gain = np.array([s[15], s[16] - s[17]]), s[18]
        rows.append(np.r_[x, better, min(gain, 300.0)])
        if len(rows) % 25 == 0:  # now and then a small push, so it also learns to recover
            mind["push"] = turn_noise * rng.normal() if rng.random() < 0.3 else 0.0
        if gain > HELP:
            act, mind["helped"] = better, mind["helped"] + 1
        else:
            act = np.clip(think(layers, x) + [mind["push"], 0], -1, 1)
        mind["last"] = act
        return pedals(act, s)

    result = drive(rd, policy, car=car, ahead=str(notes))
    notes.unlink()
    return dict(result, helped=mind["helped"] / max(1, len(rows))), np.array(rows, np.float16)


def learn(flat, data, steps, seed):
    import torch

    torch.set_num_threads(4)
    torch.manual_seed(seed)
    nn = torch.nn
    net = nn.Sequential(
        nn.Linear(INPUTS, HIDDEN), nn.Tanh(), nn.Linear(HIDDEN, HIDDEN), nn.Tanh(), nn.Linear(HIDDEN, 2)
    )  # fmt: skip
    for m, (w, b) in zip(net[::2], layers_of(flat, 2)):
        m.weight.data = torch.tensor(w.T, dtype=torch.float32).contiguous()
        m.bias.data = torch.tensor(b, dtype=torch.float32)
    data = torch.from_numpy(data)
    flip = torch.from_numpy(FLIP)
    mirror = torch.tensor([-1.0, 1.0])
    opt = torch.optim.Adam(net.parameters(), 1e-3)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 1e-3, total_steps=steps, pct_start=0.1)
    total = 0.0
    for k in range(steps):
        d = data[torch.randint(len(data), (4096,))].float()
        x, y, weight = d[:, :INPUTS], d[:, INPUTS : INPUTS + 2], 1 + d[:, -1].clamp(0, 60) / 10
        if k % 2:
            x, y = x * flip, y * mirror
        loss = (weight[:, None] * (net(x) - y) ** 2 * torch.tensor([3.0, 1.0])).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
        plan.step()
        total = 0.999 * total + 0.001 * loss.item() if k else loss.item()
    made = [v.detach().numpy().ravel() for m in net[::2] for v in (m.weight.T, m.bias)]
    return np.concatenate(made).astype(np.float64), total


if __name__ == "__main__":
    given = np.load(sys.argv[1], allow_pickle=False)
    flat, car, out = grown(given["flat"]), str(given["car"]), sys.argv[2]
    store = ROOT / "lessons"
    store.mkdir(exist_ok=True)
    seen, best = [], -1.0
    with ProcessPoolExecutor(4) as pool:
        for r in range(int(sys.argv[3])):
            begin = time.time()
            jobs = [(flat, car, k, 0.1, 1000 * r + n) for n, k in enumerate(keys("practice"))]
            jobs.sort(key=lambda j: -len(road(j[2]).route))  # the longest first, so no core waits
            laps = list(pool.map(lesson, jobs))
            seen.append(np.concatenate([rows for _, rows in laps]))
            np.save(store / f"{out.rsplit('/', 1)[-1]}-{r}.npy", seen[-1])
            helped = np.mean([v["helped"] for v, _ in laps])
            print(f"round {r}: with help {line([v for v, _ in laps])}, helped {helped:.3f}, "
                  f"{len(seen[-1])} moments, {(time.time() - begin) / 60:.0f} min", flush=True)  # fmt: skip
            flat, loss = learn(flat, np.concatenate(seen), 20000, r)
            np.savez(f"{out}-r{r}.npz", flat=flat, car=car)
            check, _ = measure(pool, flat, car, "check")
            own, laps = measure(pool, flat, car, "practice", 2)
            print(f"  learned, loss {loss:.4f}; alone: check {check:.1f}/30, practice {own:.1f}/86, "
                  f"resets {sum(v['reset'] for v in laps) / 2:.0f}, {(time.time() - begin) / 60:.0f} min", flush=True)  # fmt: skip
            if check > best:
                best = check
                np.savez(out, flat=flat, car=car)
