"""The explore engine's eyes: one small network, one picture in (docs/explore-engine.md step 3).

Out: is the way ahead open, how many metres to the wall, and 64 numbers that say what the view looks like. Four views
(east, west, north, south, by the engine's own turning) make one place vector: maze_memory.py compares those. Learned
from labelled pictures of training mazes; the same view from a slightly different spot must match better than every
other view of that maze. In play it gets the picture only.

    python devtools/explore/maze_eyes.py train --data .dev-data/explore/train --out .dev-data/explore/eyes
    python devtools/explore/maze_eyes.py check --data .dev-data/explore/check --out .dev-data/explore/eyes
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
FAR = 12.0  # metres; further away counts as this


class Eyes(nn.Module):
    def __init__(self, dims: int = 64, fine: bool = False):
        super().__init__()
        c, layers = 3, []
        for n in (24, 48, 96, 128):
            layers += [
                nn.Conv2d(c, n, 3, 2, 1, bias=False),
                nn.BatchNorm2d(n),
                nn.ReLU(inplace=True),
            ]
            c = n
        self.body = nn.Sequential(
            *layers,
            nn.AdaptiveAvgPool2d((6, 10) if fine else (3, 5)),
            nn.Flatten(),
        )  # keeps what is where
        n = 128 * (60 if fine else 15)
        self.look, self.ways = nn.Linear(n, dims), nn.Linear(n, 2)

    def forward(self, x):
        h = self.body(x)
        w = self.ways(h)
        return (
            F.normalize(self.look(h), dim=1),
            w[:, 0],
            w[:, 1],
        )  # metres as a logarithm: exact near walls


def saved(path) -> Eyes:
    """Trained eyes from a file, coarse or fine."""
    state = torch.load(path, weights_only=True)
    net = Eyes(fine=state["look.weight"].shape[1] == 128 * 60)
    net.load_state_dict(state)
    return net.eval()


def tensor(pics: np.ndarray) -> torch.Tensor:
    pics = np.array(pics)  # a copy: pictures from the screen are read-only
    return (
        torch.from_numpy(np.ascontiguousarray(pics))
        .permute(0, 3, 1, 2)
        .float()
        .div_(255)
        .sub_(0.45)
        .div_(0.25)
    )


def vary(pics: np.ndarray, rnd) -> np.ndarray:
    """More different land from the same pictures: mirrored (both visits alike), and each visit moved a very little:
    more would change what is straight ahead and how far it is."""
    pics = pics[:, :, ::-1] if rnd.random() < 0.5 else pics
    n, out = len(pics) // 2, []
    for half in (pics[:n], pics[n:]):
        dy, dx = int(rnd.integers(-1, 2)), int(rnd.integers(-3, 4))
        p = np.pad(half, ((0, 0), (6, 6), (10, 10), (0, 0)), mode="edge")
        out.append(p[:, 6 + dy : 6 + dy + half.shape[1], 10 + dx : 10 + dx + half.shape[2]])  # fmt: skip
    return np.concatenate(out)


def load(folder: str) -> list:
    out = []
    for p in sorted(Path(folder).glob("[0-9]*.npz")):
        if ".part" in p.name:
            continue
        z = np.load(p, allow_pickle=False)
        d = {k: z[k] for k in ("pics", "cell", "way", "open", "ahead")}
        n = len(set(map(tuple, d["cell"].tolist())))
        d["takes"] = len(d["way"]) // (
            4 * n
        )  # saved cell by cell, take by take, way by way
        d["seed"] = int(p.stem)
        out.append(d)
    return out


def train(a) -> int:
    torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed)
    rnd, data = np.random.default_rng(a.seed), load(a.data)
    net = Eyes(fine=a.fine)
    if a.keep_aside:  # to choose between versions without touching the check worlds
        data = data[: -a.keep_aside]
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-3)
    steps = a.epochs * len(data)
    plan = torch.optim.lr_scheduler.OneCycleLR(
        opt, 2e-3, total_steps=steps, pct_start=0.2
    )
    out, t0, k = Path(a.out), time.time(), 0
    out.mkdir(parents=True, exist_ok=True)
    for ep in range(a.epochs):
        tot = np.zeros(3)
        for i in rnd.permutation(len(data)):
            d = data[i]
            cells = len(d["way"]) // (4 * d["takes"])
            t = rnd.permutation(d["takes"])[:2]
            idx = np.arange(cells * 4).reshape(cells, 4)
            take = [
                (idx // 4) * 4 * d["takes"] + q * 4 + idx % 4 for q in t
            ]  # the same views, two takes
            v = np.concatenate([x.reshape(-1) for x in take])
            x = tensor(vary(d["pics"][v], rnd) if a.outdoors else d["pics"][v])
            x = x * (1 + 0.15 * torch.randn(len(x), 1, 1, 1)) + 0.1 * torch.randn(
                len(x), 3, 1, 1
            )  # light and colour
            e, o, m = net(x)
            n = len(v) // 2
            s = e[:n] @ e[n:].T / 0.1
            want = torch.arange(n)
            same = (F.cross_entropy(s, want) + F.cross_entropy(s.T, want)) / 2
            wide = F.binary_cross_entropy_with_logits(
                o, torch.from_numpy(d["open"][v]).float()
            )
            far = F.smooth_l1_loss(
                m, torch.from_numpy(np.log(np.clip(d["ahead"][v], 0.2, FAR))).float()
            )
            loss = same + wide + far
            if a.outdoors:  # a whole place (four views) must differ from the places next to it, not only one view
                p = e.reshape(2, -1, 4 * e.shape[1]) / 2
                q = p[0] @ p[1].T / 0.05
                one = torch.arange(len(q))
                loss = loss + (F.cross_entropy(q, one) + F.cross_entropy(q.T, one)) / 2
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            tot += [float(same), float(wide), float(far)]
        torch.save(
            net.state_dict(), out / "checkpoint.pt"
        )  # a restart loses one round at most
        k = ep + 1
        if k % max(1, a.epochs // 8) == 0 or k == a.epochs:
            print(json.dumps({"epoch": k, "same_view": round(tot[0] / len(data), 3), "open": round(tot[1] / len(data), 4),
                              "far": round(tot[2] / len(data), 4), "seconds": round(time.time() - t0)}), flush=True)  # fmt: skip
    torch.save(net.state_dict(), out / "eyes.pt")
    (out / "train.json").write_text(json.dumps({"mazes": [d["seed"] for d in data], "epochs": a.epochs, "seconds": round(time.time() - t0)}))  # fmt: skip
    return 0


@torch.no_grad()
def look(net: Eyes, d: dict):
    """Place vectors (cells, takes, 4*64), open (cells, takes, 4), metres."""
    net.eval()
    r = [net(tensor(d["pics"][i : i + 256])) for i in range(0, len(d["pics"]), 256)]
    e, o, m = (torch.cat([x[j] for x in r]).numpy() for j in range(3))
    q = d["takes"]
    return (
        e.reshape(-1, q, 4 * e.shape[1]) / 2,
        o.reshape(-1, q, 4) > 0,
        np.exp(m.reshape(-1, q, 4)),
    )


def measure(net: Eyes, data: list) -> dict:
    same, other, top, opened, metres, near = [], [], [], [], [], []
    missed, invented = [], []
    for d in data:
        e, o, m = look(net, d)
        s = (
            e[:, 0] @ e[:, 1].T
        )  # every place seen twice, against every other place of its maze
        same.append(np.diag(s))
        other.append((s - 9 * np.eye(len(s))).max(1))
        top.append(s.argmax(1) == np.arange(len(s)))
        opened.append((o == d["open"].reshape(o.shape)).ravel())
        is_open = d["open"].reshape(o.shape)
        missed.append(~o[is_open])
        invented.append(o[~is_open])
        true = np.minimum(d["ahead"], FAR).reshape(m.shape)
        metres.append(np.abs(m - true).ravel())
        near.append(np.abs(m - true)[true < 7])
    same, other = np.concatenate(same), np.concatenate(other)
    return {"places": len(same), "recognised_first": round(float(np.concatenate(top).mean()), 4),
            "same_place_match_5pct": round(float(np.quantile(same, 0.05)), 3), "best_other_match_95pct": round(float(np.quantile(other, 0.95)), 3),
            "way_open_right": round(float(np.concatenate(opened).mean()), 4), "open_ways_missed": round(float(np.concatenate(missed).mean()), 4), "open_ways_invented": round(float(np.concatenate(invented).mean()), 4), "metres_off_mean": round(float(np.concatenate(metres).mean()), 2),
            "metres_off_under_7m": round(float(np.concatenate(near).mean()), 3)}  # fmt: skip


def neighbours(net: Eyes, data: list) -> tuple:
    """How alike the nearest other places look, and how alike a place looks to itself on another visit."""
    near, same = [], []
    for d in data:
        e, _, _ = look(net, d)
        c = d["cell"].reshape(len(e), -1, 2)[:, 0]
        far = np.abs(c[:, None] - c[None]).sum(-1)
        s = e[:, 0] @ e[:, 1].T
        near.append(s[far == far[far > 0].min()])
        same.append(np.diag(s))
    return np.concatenate(near), np.concatenate(same)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["train", "check"])
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--outdoors", action="store_true", help="vary the pictures more")
    ap.add_argument(
        "--limit-from",
        help="training worlds: the limit at which 1%% of the nearest places are confused there",
    )
    ap.add_argument(
        "--fine",
        action="store_true",
        help="keeps more of where things are in the picture",
    )
    ap.add_argument(
        "--keep-aside",
        type=int,
        default=0,
        help="the last N worlds: not trained, or the only ones checked",
    )
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    if a.what == "train":
        return train(a)
    torch.set_num_threads(a.threads)
    net = saved(Path(a.out) / "eyes.pt")
    data = load(a.data)
    if a.keep_aside:
        data = data[-a.keep_aside :]
    r = {"worlds": len(data), **measure(net, data)}
    r["always_open_would_be_right"] = round(float(np.concatenate([d["open"] for d in data]).mean()), 4)  # fmt: skip
    if a.limit_from:
        limit = float(
            np.quantile(
                neighbours(net, load(a.limit_from)[: -a.keep_aside or None])[0], 0.99
            )
        )
        near, same = neighbours(net, data)
        r.update(limit=round(limit, 3), nearest_taken_for_it=round(float((near > limit).mean()), 4), known_at_that_limit=round(float((same > limit).mean()), 4))  # fmt: skip
    (Path(a.out) / ("aside.json" if a.keep_aside else "check.json")).write_text(
        json.dumps(r, indent=1)
    )
    print(json.dumps(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
