"""Learn driving from the owner's own lessons on a console (devtools/windows_pc/drive_lesson.py). Private: never published.

    python devtools/drive/drive_net.py train --lessons <folder> [<folder> ...] --out <folder> [--test <folder>]

In: the picture now and half a second ago, 192x108. Out: steering, gas, brake for the next 0.2 s. It is never told what was pressed
before: networks that know that learn to repeat it instead of looking.
With --test, a whole lesson is kept away from learning; without, the last fifth of the driving in every lesson (a first look, not a proof).
It writes numbers and presses nothing."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "windows_pc")]
W, H, EVERY, AGO, GAP = (
    192,
    108,
    3,
    5,
    50,
)  # 10 pictures a second; half a second; 5 s left out before the test part
STEERS, STRAIGHT = 0.2, 0.1  # more than this is steering, less is straight on


def labels(times, pad_t, pad, columns, ahead: float = 0.2) -> np.ndarray:
    """Steering, gas and brake, averaged over the moment right after each picture arrived: what the player did then."""
    pad_t, col = np.asarray(pad_t), [list(columns).index(c) for c in ("left_x", "gas", "brake")]  # fmt: skip
    total = np.vstack([np.zeros(3), np.cumsum(np.asarray(pad, float)[:, col], axis=0)])
    a = np.searchsorted(pad_t, times)
    b = np.maximum(np.searchsorted(pad_t, np.asarray(times) + ahead), a + 1)
    a, b = np.minimum(a, len(pad_t) - 1), np.minimum(b, len(pad_t))
    return ((total[b] - total[a]) / (b - a)[:, None]).astype(np.float32)


def driving(y: np.ndarray, reach: int = 50) -> np.ndarray:
    """Moments with gas or brake within the last or next 5 s; the rest is menus, waiting or walking."""
    used = (y[:, 1] > 0.1) | (y[:, 2] > 0.1)
    return np.convolve(used, np.ones(2 * reach + 1), "same") > 0.5


def score(steer: np.ndarray, y: np.ndarray, ago: int = AGO) -> dict:
    """How often it steers to the player's side; "starts" are turns that had not begun half a second before."""
    real = y[:, 0]
    turns = np.abs(real) > STEERS
    before = np.concatenate([np.full(ago, 9.0), real[:-ago]])
    starts = turns & (np.abs(before) < STRAIGHT)
    right = np.sign(steer) == np.sign(real)
    share = lambda m: round(float(right[m].mean()), 3) if m.any() else None  # noqa: E731

    def more(m):
        return (
            round(float(max((real[m] > 0).mean(), (real[m] < 0).mean())), 3)
            if m.any()
            else None
        )

    return {"moments": len(y), "turns": int(turns.sum()), "side_right": share(turns), "side_always_the_same": more(turns),
            "starts": int(starts.sum()), "start_side_right": share(starts), "start_side_always_the_same": more(starts),
            "steer_error": round(float(np.abs(steer - real).mean()), 3), "steer_error_always_straight": round(float(np.abs(real).mean()), 3)}  # fmt: skip


def passed(s: dict) -> bool:
    """Fixed on 2026-12-27, before the first training."""
    return bool(s["turns"] >= 200 and s["starts"] >= 40 and s["side_right"] >= 0.8 and s["start_side_right"] >= 0.65
                and s["start_side_right"] >= s["start_side_always_the_same"] + 0.1 and s["steer_error"] < s["steer_error_always_straight"])  # fmt: skip


def load(folder: Path) -> tuple:
    """(pictures, labels) of a lesson at 10 a second."""
    d = np.load(folder / "lesson.npz", allow_pickle=False)
    times = d["times"][::EVERY]
    store = folder / f"small-{W}x{H}.npy"
    if not store.exists():
        raw = subprocess.run(["ffmpeg", "-v", "error", "-threads", "4", "-i", str(folder / "video.mp4"), "-vf",
                              f"select='not(mod(n,{EVERY}))',scale={W}:{H}:flags=area", "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                             capture_output=True, check=True).stdout  # fmt: skip
        np.save(store, np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3))
    pics = np.load(store, mmap_mode="r")
    if len(pics) != len(times):
        raise ValueError(
            f"{len(pics)} pictures but {len(times)} times in {folder.name}"
        )
    return pics, labels(times, d["pad_t"], d["pad"], d["columns"])


def network():
    from torch import nn

    layers, c = [], 6
    for n in (24, 48, 96, 128, 128):
        layers += [nn.Conv2d(c, n, 3, 2, 1), nn.BatchNorm2d(n), nn.ReLU()]
        c = n
    return nn.Sequential(*layers, nn.AdaptiveAvgPool2d((3, 6)), nn.Flatten(), nn.Dropout(0.3),
                         nn.Linear(128 * 18, 128), nn.ReLU(), nn.Linear(128, 3))  # fmt: skip


def batch(pics, idx, device, rng=None):
    import torch

    two = np.concatenate([pics[idx], pics[idx - AGO]], axis=3)
    x = torch.from_numpy(two).to(device).permute(0, 3, 1, 2).float() / 255
    if rng is not None:  # other light, and the picture moved by a few points
        x = (x * float(rng.uniform(0.7, 1.4)) + float(rng.uniform(-0.05, 0.05))).clamp(
            0, 1
        )
        x = torch.roll(x, (int(rng.integers(-3, 4)), int(rng.integers(-3, 4))), (2, 3))
    return x


def steer_of(net, pics, idx, device) -> np.ndarray:
    import torch

    net.eval()
    with torch.no_grad():
        return np.concatenate([torch.tanh(net(batch(pics, i, device))[:, 0]).cpu().numpy()
                               for i in np.array_split(idx, max(1, len(idx) // 128))])  # fmt: skip


def fit(
    train: list, epochs: int, device: str, seed: int = 0, rest=lambda: None, say=print
):
    """train: (pictures, labels, moments) per lesson. The last epoch is used; the test part never chooses."""
    import torch
    from torch.nn import functional as F

    torch.manual_seed(seed)
    rng, net = np.random.default_rng(seed), network().to(device)
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=0.02)

    def jobs():
        return [
            (k, i)
            for k, (_, _, m) in enumerate(train)
            for i in np.array_split(rng.permutation(m), max(1, len(m) // 64))
        ]

    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, epochs * len(jobs()))
    for e in range(epochs):
        net.train()
        todo, total = jobs(), 0.0
        for j in rng.permutation(len(todo)):
            k, i = todo[j]
            pics, y, _ = train[k]
            want = torch.from_numpy(y[i]).to(device)
            out = net(batch(pics, i, device, rng))
            weight = (
                1 + 5 * want[:, 0].abs()
            )  # most driving is straight on; turns count more
            loss = (
                weight
                * F.smooth_l1_loss(
                    torch.tanh(out[:, 0]), want[:, 0], reduction="none", beta=0.1
                )
            ).mean() * 4
            loss = loss + F.binary_cross_entropy_with_logits(out[:, 1:], want[:, 1:])
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            total += float(loss.detach())
            rest()
        say(
            json.dumps({"epoch": e + 1, "loss": round(total / len(todo), 4)}),
            flush=True,
        )
    return net


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("train",))
    ap.add_argument("--lessons", nargs="+", required=True)
    ap.add_argument("--test")
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=20)
    a = ap.parse_args()
    import gentle
    import torch

    if a.test and Path(a.test).resolve() in [Path(f).resolve() for f in a.lessons]:
        raise SystemExit("the test lesson must not be learned from")
    gentle.begin("the driving network on the owner's lessons")
    train, test = [], []
    for f in a.lessons:
        pics, y = load(Path(f))
        ok = np.flatnonzero(driving(y))
        ok = ok[ok >= AGO]
        cut = (
            len(y) if a.test else int(ok[int(len(ok) * 0.8)])
        )  # four fifths of the driving, not of the lesson
        train.append((pics, y, ok[ok < cut - (0 if a.test else GAP)]))
        if not a.test:
            test.append((pics, y, ok[ok >= cut]))
    if a.test:
        pics, y = load(Path(a.test))
        ok = np.flatnonzero(driving(y))
        test.append((pics, y, ok[ok >= AGO]))
    if min(len(m) for *_, m in train + test) < 50:
        raise SystemExit("a lesson has too little driving in it")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    net = fit(train, a.epochs, device, rest=gentle.Breather())
    parts = [(steer_of(net, p, m, device), y, m) for p, y, m in test]
    s = score(np.concatenate([v for v, _, _ in parts]), np.concatenate([y[m] for _, y, m in parts]))  # fmt: skip
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    torch.save({k: v.cpu() for k, v in net.state_dict().items()}, out / "driver.pt")
    r = {"learned_moments": int(sum(len(m) for *_, m in train)), "whole_unseen_lesson": bool(a.test), **s,
         "passed": bool(a.test) and passed(s), "lessons": [Path(f).name for f in a.lessons], "test": a.test and Path(a.test).name}  # fmt: skip
    (out / "report.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    print(json.dumps(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
