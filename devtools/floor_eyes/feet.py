"""Floor and path in the game picture, taught by her own feet. Rule: README.md. Offline.

python feet.py cells FOLDER first|second OUT.npz     # numbers for the places beside her feet and ahead of her, with their answers
python feet.py train OUT.npz HEAD.pt
python feet.py test OUT2.npz HEAD.pt                 # the one test
python feet.py show HEAD.pt PICTURE [...]            # the picture with floor and path painted
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import map_lines as ml  # noqa: E402
from check_lines import auc, halves  # noqa: E402

W, H, GW, GH = 448, 256, 56, 32
_net = None


def net():
    global _net
    if _net is None:
        import torchvision as tv

        _net = (
            tv.models.mobilenet_v3_small(
                weights=tv.models.MobileNet_V3_Small_Weights.IMAGENET1K_V1
            )
            .features[:9]
            .eval()
        )
    return _net


@torch.no_grad()
def cells(pictures) -> np.ndarray:
    """(n, 32, 56, channels): picture numbers at two sizes, the colour, and the colour against the mean of the picture."""
    x = np.stack(
        [cv2.resize(p, (W, H), interpolation=cv2.INTER_AREA) for p in pictures]
    )
    rgb = torch.from_numpy(x[..., ::-1].copy()).permute(0, 3, 1, 2).float() / 255
    y = (rgb - torch.tensor([0.485, 0.456, 0.406])[:, None, None]) / torch.tensor(
        [0.229, 0.224, 0.225]
    )[:, None, None]
    out = []
    for i, layer in enumerate(net()):
        y = layer(y)
        if i in (3, 8):  # 8 and 16 picture points a step
            out.append(
                torch.nn.functional.interpolate(
                    y, (GH, GW), mode="bilinear", align_corners=False
                )
            )
    lab = (
        np.stack(
            [
                cv2.resize(
                    cv2.cvtColor(p, cv2.COLOR_BGR2LAB),
                    (GW, GH),
                    interpolation=cv2.INTER_AREA,
                )
                for p in x
            ]
        ).astype(np.float32)
        / 128
        - 1
    )
    flat = lab - lab[:, 10:].mean((1, 2), keepdims=True)
    return np.concatenate(
        [torch.cat(out, 1).permute(0, 2, 3, 1).numpy(), lab, flat], -1
    ).astype(np.float16)


def box(x0, y0, x1, y1):
    m = np.zeros((GH, GW), bool)
    m[round(y0 * GH) : round(y1 * GH), round(x0 * GW) : round(x1 * GW)] = True
    return m


FEET = (box(0.34, 0.74, 0.45, 0.90) | box(0.55, 0.74, 0.66, 0.90)) & ~box(
    0.41, 0.90, 0.6, 0.95
)
AHEAD = box(0.36, 0.42, 0.64, 0.66) & ~box(
    0.45, 0.5, 0.55, 0.66
)  # around her upper body: what she walks into


def moments(folder: str, run: str) -> list:
    """The labelled moments of one run: (picture file, path yes/no/None, stuck yes/no/None)."""
    root = Path(folder)
    rows = [
        json.loads(x)
        for x in (root / "datasets_genshin_walk" / run / "labels.jsonl")
        .read_text()
        .splitlines()
    ]
    rows = [
        r
        for r in rows
        if r.get("keys") and r.get("at") and (r.get("walking_hud") or 0) >= 0.55
    ]
    if not rows:
        return []
    t, maps = np.array([r["t"] for r in rows]), []
    for f in sorted((root / "game_sessions" / run / "recording").glob("*.npz")):
        z = np.load(f, allow_pickle=False)
        ends, last = np.r_[0, z["map_ends"]], -9
        for i, at in enumerate(z["t"]):
            k = int(np.abs(t - at).argmin())
            if abs(t[k] - at) > 0.15 or at - last < 1.0 or ends[i + 1] <= ends[i]:
                continue
            crop = cv2.imdecode(z["map"][ends[i] : ends[i + 1]], 1)
            if crop is None or crop.shape[:2] != (192, 192):
                continue
            last = at
            road = ml.ex.colours(crop)[0].astype(np.uint8)
            road = cv2.morphologyEx(road, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            maps.append(
                (
                    at,
                    np.array(rows[k]["at"], float),
                    cv2.distanceTransform(road, cv2.DIST_L2, 3),
                    cv2.distanceTransform(1 - road, cv2.DIST_L2, 3),
                )
            )
    out = []
    for r in rows:
        pos, votes = np.array(r["at"], float), []
        for _, p, inside, away in sorted(
            (m for m in maps if 14 <= np.hypot(*(pos - m[1])) <= 60),
            key=lambda m: abs(m[0] - r["t"]),
        )[:3]:
            x, y = np.rint(96 + pos - p).astype(int)
            votes.append(1 if inside[y, x] >= 1.5 else 0 if away[y, x] > 3 else -1)
        path = (
            votes[0]
            if len(votes) == 3 and len(set(votes)) == 1 and votes[0] >= 0
            else None
        )
        turn = (
            abs((r["way"] - r["camera"] + 180) % 360 - 180)
            if r.get("way") is not None and r.get("camera") is not None
            else 180
        )
        stuck = None
        if turn <= 30:
            stuck = (
                True
                if r.get("stuck_2s")
                else False
                if (r.get("moved_2s") or 0) >= 1.5
                else None
            )
        if path is not None or stuck is not None:
            out.append(
                (root / "datasets_genshin_walk" / run / r["frame"], path, stuck, r["t"])
            )
    return out


def one_run(job) -> dict:
    folder, run = job
    torch.set_num_threads(1)
    todo, got = [m for m in moments(folder, run) if m[0].exists()], []
    for i in range(0, len(todo), 16):
        part = [(cv2.imread(str(m[0])), m) for m in todo[i : i + 16]]
        part = [(p, m) for p, m in part if p is not None]
        for f, (_, m) in zip(cells([p for p, _ in part]), part):
            got.append(
                (
                    f[FEET],
                    f[AHEAD],
                    -1 if m[1] is None else m[1],
                    -1 if m[2] is None else int(m[2]),
                    m[3],
                )
            )
    return {"run": run, "feet": np.stack([g[0] for g in got]) if got else None, "ahead": np.stack([g[1] for g in got]) if got else None,
            "path": np.array([g[2] for g in got]), "stuck": np.array([g[3] for g in got]), "t": np.array([g[4] for g in got])}  # fmt: skip


def make(folder, half, out) -> None:
    from concurrent.futures import ProcessPoolExecutor

    runs = halves(folder)[half == "second"]
    with ProcessPoolExecutor(4) as p:
        parts = [
            r
            for r in p.map(one_run, [(folder, r) for r in runs])
            if r["feet"] is not None
        ]
    np.savez(out, run=np.concatenate([[p["run"]] * len(p["path"]) for p in parts]), **{k: np.concatenate([p[k] for p in parts]) for k in ("feet", "ahead", "path", "stuck", "t")})  # fmt: skip
    a, b = (
        np.concatenate([p["path"] for p in parts]),
        np.concatenate([p["stuck"] for p in parts]),
    )
    print(
        half,
        len(parts),
        "runs; on a path",
        (a == 1).sum(),
        "off",
        (a == 0).sum(),
        "| stuck soon",
        (b == 1).sum(),
        "walked on",
        (b == 0).sum(),
    )


class Head(torch.nn.Module):
    def __init__(self, n, mean, std):
        super().__init__()
        self.register_buffer("mean", torch.as_tensor(mean))
        self.register_buffer("std", torch.as_tensor(std))
        self.f = torch.nn.Sequential(
            torch.nn.Linear(n, 48),
            torch.nn.ReLU(),
            torch.nn.Dropout(0.3),
            torch.nn.Linear(48, 2),
        )

    def forward(self, x):  # (..., n) -> path, closed
        return self.f((x - self.mean) / self.std)


def scores(head, d) -> tuple:
    head.eval()
    with torch.no_grad():
        p = head(torch.from_numpy(d["feet"].astype(np.float32)))[..., 0].mean(1).numpy()
        c = (
            head(torch.from_numpy(d["ahead"].astype(np.float32)))[..., 1]
            .mean(1)
            .numpy()
        )
    return p, c


def dirt(d) -> np.ndarray:
    """The fixed colour rule, as in the owner's notebook of 2022 but in a colour room where light matters less: how brown is the ground?"""
    lab = d["feet"][..., -6:-3].astype(np.float32).mean(1)
    return lab


def train(src, out, epochs=30) -> None:
    d = dict(np.load(src))
    runs = sorted(set(d["run"]))
    choose = np.isin(d["run"], runs[-max(1, len(runs) // 5) :])
    fit = ~choose
    x = d["feet"][fit].astype(np.float32).reshape(-1, d["feet"].shape[-1])
    head = Head(x.shape[1], x.mean(0), x.std(0) + 1e-3)
    opt = torch.optim.AdamW(head.parameters(), 1e-3, weight_decay=1e-2)
    draw, best = np.random.default_rng(0), (-1, None)
    torch.manual_seed(0)
    sets = [
        ("feet", 0, [np.flatnonzero(fit & (d["path"] == v)) for v in (0, 1)]),
        ("ahead", 1, [np.flatnonzero(fit & (d["stuck"] == v)) for v in (0, 1)]),
    ]
    for e in range(epochs):
        head.train()
        for _ in range(60):
            loss = 0
            for key, o, (no, yes) in sets:
                i = np.r_[draw.choice(no, 32), draw.choice(yes, 32)]
                z = head(torch.from_numpy(d[key][i].astype(np.float32)))[..., o]
                want = torch.tensor([0.0] * 32 + [1.0] * 32)
                # the whole patch must be right, and each place for itself a little (it will be used alone later)
                loss = loss + torch.nn.functional.binary_cross_entropy_with_logits(z.mean(1), want) + 0.5 * torch.nn.functional.binary_cross_entropy_with_logits(z, want[:, None].expand_as(z))  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
        p, c = scores(head, d)
        a = auc(d["path"][choose & (d["path"] >= 0)] == 1, p[choose & (d["path"] >= 0)])
        b = auc(
            d["stuck"][choose & (d["stuck"] >= 0)] == 1, c[choose & (d["stuck"] >= 0)]
        )
        if np.nan_to_num(a) + np.nan_to_num(b) > best[0]:
            best = (
                np.nan_to_num(a) + np.nan_to_num(b),
                {k: v.clone() for k, v in head.state_dict().items()},
                e,
                a,
                b,
            )
    head.load_state_dict(best[1])
    lab, on = dirt(d), d["path"] >= 0
    colour = [
        auc(d["path"][choose & on] == 1, s * lab[choose & on][:, c])
        for c in range(3)
        for s in (1, -1)
    ]
    fits = [
        auc(d["path"][fit & on] == 1, s * lab[fit & on][:, c])
        for c in range(3)
        for s in (1, -1)
    ]
    rule = int(np.argmax(fits))
    p, c = scores(head, d)
    w = choose & (d["stuck"] == 0)
    torch.save(
        {
            "head": head.state_dict(),
            "n": x.shape[1],
            "rule": rule,
            "limit": float(np.quantile(c[w], 0.85)),
        },
        out,
    )
    print(
        f"choosing runs: path {best[3]:.3f} (best fixed colour {colour[rule]:.3f}), closed {best[4]:.3f}, epoch {best[2]}"
    )


def load(path) -> tuple:
    k = torch.load(path, weights_only=True)
    head = Head(k["n"], torch.zeros(k["n"]), torch.ones(k["n"]))
    head.load_state_dict(k["head"])
    return head.eval(), k


def test(src, path) -> None:
    d, (head, k) = dict(np.load(src)), load(path)
    p, c = scores(head, d)
    lab, runs, draw = dirt(d), sorted(set(d["run"])), np.random.default_rng(0)
    colour = (1, -1)[k["rule"] % 2] * lab[:, k["rule"] // 2]
    for name, key, s in (
        ("path", "path", p),
        ("path, fixed colour", "path", colour),
        ("closed", "stuck", c),
    ):
        on = d[key] >= 0
        lows = []
        for _ in range(500):
            i = np.concatenate(
                [
                    np.flatnonzero(on & (d["run"] == r))
                    for r in draw.choice(runs, len(runs))
                ]
            )
            lows.append(auc(d[key][i] == 1, s[i]))
        print(
            f"{name}: AUC {auc(d[key][on] == 1, s[on]):.3f} (95 % {np.nanpercentile(lows, 2.5):.3f} to {np.nanpercentile(lows, 97.5):.3f}), yes {(d[key] == 1).sum()}, no {(d[key] == 0).sum()}"
        )
    # harder: only the first moment of each time she got stuck, when nothing was wrong yet in the 2 seconds before
    first = np.array([v == 1 and not ((d["run"] == r) & (d["stuck"] == 1) & (d["t"] < t) & (d["t"] > t - 2.1)).any() for v, r, t in zip(d["stuck"], d["run"], d["t"])])  # fmt: skip
    n0 = d["stuck"] == 0
    print(f"closed, first moments only: AUC {auc(np.r_[np.ones(first.sum()), np.zeros(n0.sum())] == 1, np.r_[c[first], c[n0]]):.3f}, {first.sum()} times, found at 15 % false alarms {(c[first] > np.quantile(c[n0], 0.85)).mean():.2f}")  # fmt: skip
    y, n = d["stuck"] == 1, d["stuck"] == 0
    print(
        f"closed with the limit of the first half: found {(c[y] > k['limit']).mean():.2f}, false alarms {(c[n] > k['limit']).mean():.2f}; at 15 % false alarms: {(c[y] > np.quantile(c[n], 0.85)).mean():.2f}"
    )


def paint(head, picture) -> np.ndarray:
    """Path yellow, other free ground green, closed red; the clearer the surer."""
    with torch.no_grad():
        z = torch.sigmoid(
            head(torch.from_numpy(cells([picture])[0].astype(np.float32)))
        ).numpy()
    z = cv2.resize(z, picture.shape[1::-1], interpolation=cv2.INTER_LINEAR)
    path, shut = z[..., :1], z[..., 1:]
    colour = shut * np.array([40, 40, 230.0]) + (1 - shut) * (
        path * np.array([0, 220, 255.0]) + (1 - path) * np.array([60, 200, 60.0])
    )
    return np.clip(0.55 * picture + 0.45 * colour, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "show":
        head = load(rest[0])[0]
        for f in rest[1:]:
            cv2.imwrite(
                str(Path(f).with_suffix("")) + "_floor.png", paint(head, cv2.imread(f))
            )
    else:
        {"cells": make, "train": train, "test": test}[what](*rest)
