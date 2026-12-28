"""A small fast network that finds monsters in one game picture (dev only). For any game; pictures stay where they are.

    python devtools/enemy_eyes/eyes.py train --data <folder> --out <folder> [--device cuda] [--start <eyes.pt>]
    python devtools/enemy_eyes/eyes.py check --data <folder> --weights <eyes.pt>     # new places only, once

A data folder has ``img/`` and ``labels.jsonl``, one line per picture:
    {"img": "a01.jpg", "place": "bridge-north", "series": "a", "t": 12.5, "boxes": [[x0, y0, x1, y1], ...], "unsure": [[...]]}
Two more, if known: "light" ("day", "evening", "rain", ...) and "bar": true when a health bar or a red mark can be seen in this picture.
Boxes are 0..1 of the picture, around the whole monster; an empty list means "looked, none here". ``unsure`` is not judged.
Whole places are kept apart for the check, never single pictures: pictures of one place look alike and would flatter the score.

The network is the one of our Luanti shooter (MobileNetV3-Small with a small feature pyramid, 448 x 256 in, 56 x 32 squares out).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F


_spec = importlib.util.spec_from_file_location("shooter_eyes", Path(__file__).resolve().parents[1] / "luanti_shooter" / "eyes.py")  # fmt: skip
shooter = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shooter)
W, H, PC, PR = shooter.W, shooter.H, shooter.PC, shooter.PR
SMALL = (
    0.04  # monsters lower than this share of the picture are too far away to be judged
)


def read(folder) -> list:
    folder = Path(folder)
    rows = [
        json.loads(x)
        for x in (folder / "labels.jsonl").read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    for r in rows:
        r["file"] = str(folder / "img" / r["img"])
    return rows


def picture(row) -> np.ndarray:
    im = cv2.imread(row["file"])
    if im is None:
        raise SystemExit(f"cannot read {row['file']}")
    return cv2.resize(im[..., ::-1], (W, H), interpolation=cv2.INTER_AREA)


def split(rows, share=0.25, seed=1) -> tuple:
    """Whole places for training and for the check."""
    places = sorted({r["place"] for r in rows})
    if len(places) < 2:
        raise SystemExit("pictures from at least 2 places are needed; better 8 or more")
    np.random.default_rng(seed).shuffle(places)
    kept = set(places[: max(1, round(share * len(places)))])
    return [r for r in rows if r["place"] not in kept], [
        r for r in rows if r["place"] in kept
    ]


def target(row) -> tuple:
    """Squares: 0 nothing, 1 monster, -1 not judged; and where its middle is and how high it is."""
    k, o = np.zeros((PR, PC), np.int64), np.zeros((3, PR, PC), np.float32)
    jj, ii = np.mgrid[0:PR, 0:PC]
    todo = [(b, -1) for b in row.get("unsure", [])] + [(b, 1) for b in row["boxes"]]
    for (x0, y0, x1, y1), kind in sorted(todo, key=lambda q: (q[0][3] - q[0][1], q[1])):
        h, w, cx, cy = y1 - y0, x1 - x0, (x0 + x1) / 2, (y0 + y1) / 2
        # the middle of the box: its corners are mostly background
        inside = (np.abs((ii + 0.5) / PC - cx) <= max(0.3 * w, 0.5 / PC)) & (
            np.abs((jj + 0.5) / PR - cy) <= max(0.35 * h, 0.5 / PR)
        )
        k[inside] = kind if h >= SMALL else -1
        o[0][inside], o[1][inside] = (
            ((cx * PC) - (ii + 0.5))[inside],
            ((cy * PR) - (jj + 0.5))[inside],
        )
        o[2][inside] = math.log(max(h, 1e-3))
    return k, o


def loss_of(p, k, o):
    logit = torch.stack([p[:, 0], torch.logsumexp(p[:, 1:3], 1)], 1)
    ce = F.cross_entropy(
        logit,
        k,
        weight=torch.tensor([1.0, 3.0], device=p.device),
        ignore_index=-1,
        reduction="none",
    )
    pt = torch.exp(-F.cross_entropy(logit, k, ignore_index=-1, reduction="none"))
    some = (k > 0).float()
    n = some.sum().clamp(20)
    where = (
        F.smooth_l1_loss(p[:, 3:], o, reduction="none", beta=0.3).sum(1) * some
    ).sum() / n
    return (ce * (1 - pt) ** 1.5).sum() / n + 0.4 * where


def decode(p, least=0.5) -> list:
    """Monsters: (x, y, height, sureness), all 0..1 of the picture; x, y is the middle."""
    prob = (
        1
        - torch.softmax(torch.stack([p[0], torch.logsumexp(p[1:3], 0)]), 0)[0]
        .cpu()
        .numpy()
    )
    off, out = p[3:].cpu().numpy(), []
    while len(out) < 12:
        j, i = np.unravel_index(prob.argmax(), prob.shape)
        if prob[j, i] < least:
            break
        h = float(np.exp(np.clip(off[2, j, i], -5, 0)))
        x, y = (i + 0.5 + off[0, j, i]) / PC, (j + 0.5 + off[1, j, i]) / PR
        out.append((float(x), float(y), h, float(prob[j, i])))
        r = max(1, round(0.5 * h * PR))
        jj, ii = np.mgrid[0 : prob.shape[0], 0 : prob.shape[1]]
        # around its middle, not around the square that spoke; and that square itself, so this always ends
        prob[(np.abs(jj + 0.5 - y * PR) <= r) & (np.abs(ii + 0.5 - x * PC) <= r)] = 0
        prob[j, i] = 0
    return out


def load(weights, device="cpu"):
    m = shooter.Eyes()
    m.load_state_dict(
        torch.load(weights, map_location=device, weights_only=True)["state"]
    )
    return m.eval().to(device)


@torch.no_grad()
def look(model, bgr, least=0.5) -> list:
    """One picture as OpenCV gives it."""
    small = cv2.resize(bgr[..., ::-1], (W, H), interpolation=cv2.INTER_AREA)
    x = (
        torch.from_numpy(small.copy())
        .permute(2, 0, 1)[None]
        .to(next(model.parameters()).device)
    )
    return decode(model(x)[0][0], least)


def judge(rows, answers) -> dict:
    """Found: the middle of an answer lies in the monster's box. Alarms count only where no monster and nothing unsure is.
    A false alarm that stays for several pictures of one series is one alarm (that is what a player would notice)."""
    found = seen = false_pictures = alarms = 0
    minutes, last = 0.0, {}

    def inside(q, b, more=0.0):
        return b[0] - more <= q[0] <= b[2] + more and b[1] - more <= q[1] <= b[3] + more

    for r, got in sorted(
        zip(rows, answers),
        key=lambda x: (x[0]["place"], x[0].get("series", ""), x[0].get("t", 0)),
    ):
        for b in r["boxes"]:
            if b[3] - b[1] >= SMALL:
                seen += 1
                found += any(inside(q, b) for q in got)
        wrong = any(
            not any(inside(q, b, 0.02) for b in r["boxes"] + r.get("unsure", []))
            for q in got
        )
        key, t = (r["place"], r.get("series", "")), r.get("t", 0)
        before_t, before_wrong = last.get(key, (None, False))
        gap = 0 if before_t is None else t - before_t
        minutes += gap / 60 if 0 < gap <= 5 else 0
        false_pictures += wrong
        alarms += wrong and not (before_wrong and gap <= 5)
        last[key] = (t, wrong)
    return {"pictures": len(rows), "monsters": seen, "found": found, "found_share": round(found / seen, 3) if seen else None,
            "false_alarms": int(alarms), "false_pictures": int(false_pictures), "minutes": round(minutes, 2),
            "false_alarms_a_minute": round(alarms / minutes, 2) if minutes else None}  # fmt: skip


def _hit(q, boxes, more=0.0) -> bool:
    return any(b[0] - more <= q[0] <= b[2] + more and b[1] - more <= q[1] <= b[3] + more for b in boxes)  # fmt: skip


def report(rows, answers) -> dict:
    """More about the same answers; the rule for a pass does not use it. ``precision``: answers that lie on a monster, of all that can be
    judged. ``by_light`` and ``by_place``: the same numbers for each. ``before_the_bar_s``: in series where a bar or mark comes into sight
    later, how many seconds earlier the monster was found (0 = not before the bar); only series that begin without one count."""
    right = wrong = 0
    for r, got in zip(rows, answers):
        for q in got:
            on = _hit(q, r["boxes"])
            right += on
            wrong += not on and not _hit(q, r["boxes"] + r.get("unsure", []), 0.02)

    def groups(key):
        out = {}
        for name in sorted({str(r.get(key, "not said")) for r in rows}):
            both = [(r, a) for r, a in zip(rows, answers) if str(r.get(key, "not said")) == name]  # fmt: skip
            j = judge([r for r, _ in both], [a for _, a in both])
            out[name] = {k: j[k] for k in ("monsters", "found_share", "false_alarms_a_minute")}  # fmt: skip
        return out

    series = {}
    for r, got in zip(rows, answers):
        if r.get("series"):
            series.setdefault((r["place"], r["series"]), []).append((r.get("t", 0), bool(r.get("bar")), any(_hit(q, r["boxes"]) for q in got)))  # fmt: skip
    early = []
    for looks in series.values():
        looks.sort()
        bar = next((t for t, b, _ in looks if b), None)
        if bar is None or looks[0][1]:
            continue
        first = next((t for t, _, f in looks if f and t < bar), bar)
        early.append(round(bar - first, 2))
    return {"precision": round(right / (right + wrong), 3) if right + wrong else None, "by_light": groups("light"), "by_place": groups("place"),
            "before_the_bar_s": {"series": len(early), "found_before": sum(e > 0 for e in early), "median": float(np.median(early)) if early else None}}  # fmt: skip


def check(model, rows, least=0.5) -> dict:
    ms, answers = [], []
    for r in rows:
        im = picture(r)[..., ::-1]
        t = time.perf_counter()
        answers.append(look(model, im, least))
        ms.append((time.perf_counter() - t) * 1000)
    s = judge(rows, answers)
    s |= {
        "ms": round(float(np.median(ms)), 1),
        "places": sorted({r["place"] for r in rows}),
    }
    enough = s["monsters"] >= 50 and s["minutes"] >= 5 and len(s["places"]) >= 3
    good = bool(
        enough
        and s["found_share"] >= 0.8
        and s["false_alarms_a_minute"] <= 1
        and s["ms"] <= 100
    )
    slow = round(float(np.percentile(ms, 95)), 1) if ms else None
    return s | {"enough_to_judge": enough, "pass": good, "ms_slowest_20th": slow, "report": report(rows, answers)}  # fmt: skip


@torch.no_grad()
def steady(m, X, batch, device, most=30) -> None:
    """Measure the network's running averages again on training pictures: after few steps they are still the old ones."""
    norms = [x for x in m.modules() if isinstance(x, torch.nn.BatchNorm2d)]
    old = [x.momentum for x in norms]
    for x in norms:
        x.reset_running_stats()
        x.momentum = None  # a plain average
    m.train()
    for i in range(0, min(len(X), most * batch), batch):
        if len(X[i : i + batch]) > 1:
            m(X[i : i + batch].float().to(device))
    for x, v in zip(norms, old):
        x.momentum = v


def train(a) -> dict:
    torch.manual_seed(a.seed)
    fit, kept = split(read(a.data), seed=a.seed)
    X = torch.from_numpy(np.stack([picture(r) for r in fit])).permute(0, 3, 1, 2)
    K, Off = (torch.from_numpy(np.stack(v)) for v in zip(*[target(r) for r in fit]))
    m = shooter.Eyes(pretrained=not a.start and not a.no_pretrained)
    if a.start:
        m.load_state_dict(
            torch.load(a.start, map_location="cpu", weights_only=True)["state"]
        )
    m, g = m.to(a.device), torch.Generator().manual_seed(a.seed)
    opt = torch.optim.AdamW(m.parameters(), lr=a.lr, weight_decay=0.02)
    steps = a.epochs * math.ceil(len(X) / a.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=steps)
    out, best = Path(a.out), None
    out.mkdir(parents=True, exist_ok=True)
    print(
        json.dumps(
            {
                "training_pictures": len(fit),
                "check_pictures": len(kept),
                "check_places": sorted({r["place"] for r in kept}),
            }
        ),
        flush=True,
    )
    for ep in range(1, a.epochs + 1):
        m.train()
        order = torch.randperm(len(X), generator=g)
        for i in range(0, len(X), a.batch):
            j = order[i : i + a.batch]
            if len(j) < 2:  # one picture alone breaks the batch statistics
                sched.step()
                continue
            x, k, o = X[j].float(), K[j].clone(), Off[j].clone()
            f = torch.rand(len(j), generator=g) < 0.5
            x[f], k[f], o[f] = x[f].flip(-1), k[f].flip(-1), o[f].flip(-1)
            o[f, 0] = -o[f, 0]
            r = shooter.dice(len(j), g)
            x = (
                x * r(0.55, 1.35, 1) * r(0.9, 1.1, 3)
                + torch.randn(x.shape, generator=g) * r(0, 5, 1)
            ).clamp(0, 255)  # day, evening, rain
            loss = loss_of(m(x.to(a.device))[0], k.to(a.device), o.to(a.device))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            sched.step()
        if ep % a.every and ep != a.epochs:
            continue
        steady(m, X, a.batch, a.device)
        s = check(m.eval(), kept)
        worth = (s["found_share"] or 0) - 0.05 * s["false_alarms"] / max(
            1, len(kept) / 100
        )
        print(json.dumps({"epoch": ep, "loss": round(loss.item(), 3), **s}), flush=True)
        if best is None or worth >= best[0]:
            best = (worth, s)
            torch.save(
                {
                    "state": {n: v.cpu() for n, v in m.state_dict().items()},
                    "check": json.dumps(s),
                },
                out / "eyes.pt",
            )
    (out / "practice.json").write_text(json.dumps(best[1], indent=1))
    return best[1]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--data", required=True)
    t.add_argument("--out", required=True)
    t.add_argument(
        "--start", help="weights to start from, for example the Luanti shooter's"
    )
    t.add_argument("--no-pretrained", action="store_true")
    t.add_argument("--device", default="cpu")
    t.add_argument("--epochs", type=int, default=20)
    t.add_argument("--batch", type=int, default=16)
    t.add_argument("--lr", type=float, default=2e-3)
    t.add_argument("--every", type=int, default=2)
    t.add_argument("--seed", type=int, default=1)
    c = sub.add_parser("check")
    c.add_argument("--data", required=True)
    c.add_argument("--weights", required=True)
    c.add_argument("--device", default="cpu")
    a = ap.parse_args(argv)
    print(
        json.dumps(
            train(a)
            if a.cmd == "train"
            else check(load(a.weights, a.device), read(a.data)),
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
