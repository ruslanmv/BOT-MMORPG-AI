"""Train the picture player on lessons (devtools/tuxracer/lessons.py).   python teach.py LESSONS_DIR OUT.pt --minutes 10 [--start old.pt]"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from look import Net  # noqa: E402

GAP = 2  # lessons keep ten pictures a second: a fifth of a second


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("lessons")
    ap.add_argument("out")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--start")
    ap.add_argument("--keep", default="", help="lessons of this course are only used to check")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    seen, say, now, old, held, n = [], [], [], [], [], 0
    for f in sorted(Path(a.lessons).glob("*.npz")):
        d = np.load(f, allow_pickle=False)
        k = len(d["seen"])
        if k < 10:
            continue
        seen.append(d["seen"])
        say.append(d["said"][:, :3])
        i = np.arange(k)
        now.append(i + n)
        old.append(np.maximum(0, i - GAP) + n)
        held.append(np.full(k, (a.keep in f.name) if a.keep else rng.random() < 0.1))
        n += k
    seen, say = np.concatenate(seen), np.concatenate(say)
    now, old, held = np.concatenate(now), np.concatenate(old), np.concatenate(held)
    train, test = np.flatnonzero(~held), np.flatnonzero(held)
    print(n, "pictures,", len(test), "kept back; paddling", round(float(say[:, 1].mean()), 2), "braking", round(float(say[:, 2].mean()), 3), flush=True)  # fmt: skip
    pix, says = torch.from_numpy(seen), torch.from_numpy(say)
    net = Net()
    if a.start:
        net.load_state_dict(torch.load(a.start, weights_only=True))
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=1e-3)

    def batch(i, change):
        x = torch.cat([pix[now[i]], pix[old[i]]], -1).movedim(-1, 1).float() / 127.5 - 1
        y = says[now[i]].clone()
        if change:  # other light, other colours, mirrored
            m = torch.rand(len(i)) < 0.5
            x[m] = x[m].flip(-1)
            y[m, 0] *= -1
            x = x * (0.75 + 0.5 * torch.rand(len(i), 1, 1, 1)) + 0.4 * (torch.rand(len(i), 1, 1, 1) - 0.5)
            x = x + 0.16 * (torch.rand(len(i), 3, 1, 1).repeat(1, 2, 1, 1) - 0.5)
        return x, y

    def loss(out, y):
        t, p, b = out
        bce = torch.nn.functional.binary_cross_entropy_with_logits
        return ((t - y[:, 0]) ** 2).mean() + 0.3 * bce(p, y[:, 1]) + 0.3 * bce(b, y[:, 2])

    def check():
        net.eval()
        e, same, zero, sign, k = 0.0, 0.0, 0.0, 0.0, 0
        with torch.inference_mode():
            for s in range(0, len(test), 512):
                x, y = batch(test[s : s + 512], False)
                t, p, _ = net(x)
                e += float((t - y[:, 0]).abs().sum())
                zero += float(y[:, 0].abs().sum())
                same += float(((p > 0) == (y[:, 1] > 0.5)).sum())
                big = y[:, 0].abs() > 0.3
                sign += float((torch.sign(t[big]) == torch.sign(y[big, 0])).float().mean()) * len(y)
                k += len(y)
        net.train()
        return f"steering error {e / k:.3f} (never steering {zero / k:.3f}), right side {sign / k:.1%}, paddling right {same / k:.1%}"

    t0, step, total = time.time(), 0, a.minutes * 60
    last = t0
    while (now_s := time.time() - t0) < total:
        for g in opt.param_groups:
            g["lr"] = 1e-3 * max(0.03, 1 - now_s / total)
        x, y = batch(rng.choice(train, 128), True)
        l = loss(net(x), y)  # noqa: E741
        opt.zero_grad()
        l.backward()
        opt.step()
        step += 1
        if time.time() - last > 60:
            last = time.time()
            print(f"{now_s / 60:.1f} min, step {step}, loss {float(l):.3f}, {check()}", flush=True)
    print("done:", step, "steps,", check(), flush=True)
    torch.save(net.state_dict(), a.out)


if __name__ == "__main__":
    main()
