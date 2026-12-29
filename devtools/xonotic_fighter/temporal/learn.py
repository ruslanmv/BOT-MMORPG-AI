"""Train and check the new eyes on recorded clips (docs/xonotic-temporal.md, training plan steps 2 and 3).

  python -m devtools.xonotic_fighter.temporal.learn spatial  --data <learn> --out <folder>
  python -m devtools.xonotic_fighter.temporal.learn temporal --data <learn> --out <folder> --start <folder>/spatial.pt
  python -m devtools.xonotic_fighter.temporal.learn check    --data <practice arenas> --model <folder>/temporal.pt

An interrupted training goes on from its last finished epoch. The check uses arenas that were never trained on."""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "windows_pc")]
import gentle  # noqa: E402

from .. import fighter  # noqa: E402
from .motor import decode  # noqa: E402
from .vision import ArenaVision, KnowingVision, Prediction, load_eyes  # noqa: E402

GH, GW = 45, 80
SMALLEST = 0.03  # of the height; smaller fighters are neither asked for nor counted
STEP, WARM = 16, 4
# columns of `rows` in a clip, see clips.py
STAMP, TIME, NUMBER, SCREEN, TEAM, GOOD, YAW, PITCH, HEALTH = range(9)


def boxes_at(rows, boxes: list, when: float) -> list | None:
    """Where every fighter was at this moment, between the two label readings around it; None: not known."""
    j = int(np.searchsorted(rows[:, STAMP], when))
    if j < 1 or j >= len(rows) or rows[j, STAMP] - rows[j - 1, STAMP] > 0.25:
        return None
    if rows[j, SCREEN] != 0 or rows[j - 1, SCREEN] != 0:
        return None
    w = (when - rows[j - 1, STAMP]) / (rows[j, STAMP] - rows[j - 1, STAMP])
    a, b = {x[1]: x for x in boxes[j - 1]}, {x[1]: x for x in boxes[j]}
    if a.keys() != b.keys():  # one comes into view just now: unclear
        return None
    return [
        [*a[k][:2], *((1 - w) * a[k][i] + w * b[k][i] for i in range(2, 6))] for k in a
    ]


def colour_fit(clip: dict, delay: float, most: int = 400) -> tuple:
    """How much more of the team colour is inside the boxes than beside them, if pictures were this old."""
    score, rows = [], clip["rows"]
    use = [i for i in range(4, len(rows)) if clip["boxes"][i] and (rows[i - 4 : i + 1, SCREEN] == 0).all()]  # fmt: skip
    for i in use[:: max(1, len(use) // most)]:
        im = clip["pictures"][i].astype(np.int16)
        for side, _, left, top, right, bottom in boxes_at(rows, clip["boxes"], rows[i, STAMP] - delay) or []:  # fmt: skip
            if not 0.08 < bottom - top < 0.6 or left <= 0 or right >= 1:
                continue
            own = 0 if side == 0 else 2
            hit = im[..., own] - np.maximum(im[..., 1], im[..., 2 - own]) > 60
            y, x0, x1 = slice(int(top * 180), int(bottom * 180) + 1), int(left * 320), int(right * 320) + 1  # fmt: skip
            q = int(1.5 * (right - left) * 320) + 1
            beside = np.concatenate([hit[y, max(0, x0 - q) : x0].ravel(), hit[y, x1 : x1 + q].ravel()])  # fmt: skip
            if beside.size:
                score.append(float(hit[y, x0:x1].mean() - beside.mean()))
    return (float(np.mean(score)) if score else 0.0), len(score)


def delay_of(clip: dict) -> float:
    """How old the pictures of this clip were when they arrived (seconds)."""
    tried = {
        round(0.0125 * k, 4): colour_fit(clip, 0.0125 * k)[0] for k in range(0, 29)
    }
    return max(tried, key=tried.get)


def align(clip: dict, delay: float) -> dict:
    """Give every picture the boxes of the moment it shows. Also while the view turns: our player turns whenever it sees
    somebody, and leaving those pictures out (as before) threw away 95 of 100 fighters."""
    rows, boxes = clip["rows"].copy(), []
    for i in range(len(rows)):
        b = boxes_at(clip["rows"], clip["boxes"], rows[i, STAMP] - delay)
        rows[i, GOOD] = float(b is not None and rows[i, SCREEN] == 0)
        boxes.append(b or [])
    return {**clip, "rows": rows, "boxes": boxes, "delay": delay}


def one(f: Path) -> dict:
    with np.load(f, allow_pickle=False) as z:
        return {"name": Path(f).stem, "pictures": z["pictures"], "rows": z["rows"], "boxes": json.loads(str(z["boxes"])),
                "filmed": int(z["filmed_fps"]) if "filmed_fps" in z else 10}  # fmt: skip


def load(folder: Path) -> list:
    clips = [one(f) for f in sorted(Path(folder).glob("*.npz"))]
    if not clips:
        raise SystemExit(f"no clips in {folder}")
    out, ages = [], {}
    for c in clips:  # a clip with few fighters cannot say how old its pictures are: it takes the others' answer
        c["age"] = delay_of(c)
        if colour_fit(c, c["age"])[1] >= 40:
            ages.setdefault(c["filmed"], []).append(c["age"])
    for c in clips:
        few = colour_fit(c, c["age"])[1] < 40
        delay = float(np.median(ages[c["filmed"]])) if few and c["filmed"] in ages else c["age"]  # fmt: skip
        out.append(align(c, delay))
        fit = [round(colour_fit(c, d)[0], 3) for d in (0.0, delay)]
        print(json.dumps({"clip": c["name"], "picture_age_s": delay, "colour_in_boxes_before_after": fit, "usable": int(out[-1]["rows"][:, GOOD].sum())}), flush=True)  # fmt: skip
    return out


def motion(rows) -> np.ndarray:
    """Time since the last picture and our last turning, as motor.Motor gives them."""
    dt = np.diff(rows[:, STAMP], prepend=rows[0, STAMP])
    return np.stack([np.clip(dt, 0, 0.25) / 0.1, rows[:, YAW] / fighter.FAST, rows[:, PITCH] / fighter.FAST], 1).astype(np.float32)  # fmt: skip


def target(boxes: list, good: bool) -> tuple:
    """Per square: how near a fighter's middle (1 = there), its side, its place and size; and where to look at all."""
    near, side = np.zeros((GH, GW), np.float32), np.full((GH, GW), -100, np.int64)
    place, care = np.zeros((4, GH, GW), np.float32), np.full((GH, GW), float(good), np.float32)  # fmt: skip
    vs, us = np.mgrid[:GH, :GW]
    for red_blue, _, left, top, right, bottom in sorted(
        boxes, key=lambda b: b[5] - b[3]
    ):
        w, h, x, y = right - left, bottom - top, (left + right) / 2 * GW, (top + bottom) / 2 * GH  # fmt: skip
        u, v = min(GW - 1, int(x)), min(GH - 1, int(y))
        if h < SMALLEST:
            care[max(0, v - 1) : v + 2, max(0, u - 1) : u + 2] = 0
            continue
        spread = max(0.7, min(w * GW, h * GH) / 6)
        near = np.maximum(near, np.exp(-((us - u) ** 2 + (vs - v) ** 2) / (2 * spread**2)).astype(np.float32))  # fmt: skip
        near[v, u], side[v, u] = 1.0, int(red_blue)
        place[:, v, u] = x - u, y - v, w, h
    return near, side, place, care


def dense_loss(raw, near, side, place, care) -> torch.Tensor:
    """Center focal loss, side, place and size, for [N, 7, 45, 80] of evidence."""
    p = raw[:, 0].sigmoid().clamp(1e-5, 1 - 1e-5)
    at = near == 1
    there = -((1 - p) ** 2) * p.log() * at
    empty = -((1 - near) ** 4) * p**2 * (1 - p).log() * ~at
    n = (at * care).sum().clamp(min=1)
    loss = ((there + empty) * care).sum() / n
    if bool(at.any()):
        ok = at & (care > 0) & (side >= 0)
        if bool(ok.any()):
            cells = raw.permute(0, 2, 3, 1)[ok]
            loss = loss + F.cross_entropy(cells[:, 1:3], side[ok])
            want = place.permute(0, 2, 3, 1)[ok]
            got = cells[:, 3:7].sigmoid()
            loss = loss + F.smooth_l1_loss(got[:, :2], want[:, :2], beta=0.1) + 5 * F.smooth_l1_loss(got[:, 2:], want[:, 2:], beta=0.05)  # fmt: skip
    return loss


def sequences(clip: dict, length: int) -> list:
    """Starts of unbroken pieces: no long gap, and never from one life into the next."""
    r = clip["rows"]
    cut = np.zeros(len(r), bool)
    cut[1:] = (np.diff(r[:, STAMP]) > 0.25) | (
        (r[1:, SCREEN] == 0) & (r[:-1, SCREEN] == 1)
    )
    breaks = np.cumsum(cut)
    return [
        i for i in range(0, len(r) - length + 1) if breaks[i] == breaks[i + length - 1]
    ]


def zoom(pics, boxes: list, rng) -> tuple:
    """A random part of the pictures (the same for all of them), made as big as the whole again."""
    part = float(rng.uniform(0.55, 1.0))
    h, w = pics.shape[1:3]
    ch, cw = int(h * part), int(w * part)
    y, x = int(rng.integers(h - ch + 1)), int(rng.integers(w - cw + 1))
    t = (
        torch.from_numpy(pics[:, y : y + ch, x : x + cw].copy())
        .permute(0, 3, 1, 2)
        .float()
    )
    t = F.interpolate(t, size=(h, w), mode="bilinear", align_corners=False)
    out = []
    for bs in boxes:
        keep = []
        for b in bs:
            a = [
                (b[2] * w - x) / cw,
                (b[3] * h - y) / ch,
                (b[4] * w - x) / cw,
                (b[5] * h - y) / ch,
            ]
            c = [min(1.0, max(0.0, v)) for v in a]
            if (c[2] - c[0]) * (c[3] - c[1]) > 0.4 * (a[2] - a[0]) * (a[3] - a[1]):
                keep.append([b[0], b[1], *c])
        out.append(keep)
    return t.permute(0, 2, 3, 1).round().byte().numpy(), out


def batch(
    clips: list, picks: list, length: int, rng, dev: str, strong: bool = False
) -> dict:
    """Pieces of clips; sometimes mirrored, sometimes with red and blue swapped everywhere, and with other light."""
    x, m, screen, team, dense = [], [], [], [], []
    for c, i in picks:
        clip, sl = clips[c], slice(i, i + length)
        pics, r = clip["pictures"][sl], clip["rows"][sl]
        mo, own, boxes = motion(clip["rows"])[sl].copy() if length > 1 else np.zeros((length, 3), np.float32), r[:, TEAM].astype(int), clip["boxes"][sl]  # fmt: skip
        if rng.random() < 0.5:
            pics, own = pics[..., ::-1], np.where(own < 2, 1 - own, own)
            boxes = [[[1 - b[0], *b[1:]] for b in bs] for bs in boxes]
        if rng.random() < 0.5:
            pics, mo[:, 1] = pics[:, :, ::-1], -mo[:, 1]
            boxes = [[[b[0], b[1], 1 - b[4], b[3], 1 - b[2], b[5]] for b in bs] for bs in boxes]  # fmt: skip
        cut = strong and rng.random() < 0.6
        if cut:  # fighters of other sizes, on other places; our team's bar may be gone, so do not ask for it
            pics, boxes = zoom(pics, boxes, rng)
            r, own = r.copy(), np.full(length, -1)
            r[:, SCREEN] = -1
        t = torch.from_numpy(pics.copy()).float() / 127.5 - 1
        if strong:
            grey, middle = t.mean(-1, keepdim=True), t.mean()
            t = grey + (t - grey) * float(rng.uniform(0.6, 1.4))
            t = (t - middle) * float(rng.uniform(0.6, 1.5)) + middle
            t = t + torch.from_numpy(rng.normal(0, 0.05, 3)).float()
        x.append(t * float(rng.uniform(0.7, 1.3)) + float(rng.normal(0, 0.12)))
        m.append(torch.from_numpy(mo))
        screen.append(torch.from_numpy(r[:, SCREEN].astype(np.int64)))
        team.append(
            torch.from_numpy(np.where(r[:, SCREEN] == 0, own, -1).astype(np.int64))
        )
        dense.append([torch.from_numpy(np.stack(v)) for v in zip(*(target(b, bool(g)) for b, g in zip(boxes, r[:, GOOD])))])  # fmt: skip
    return {"x": torch.stack(x).permute(0, 1, 4, 2, 3).to(dev), "motion": torch.stack(m).to(dev), "screen": torch.stack(screen).to(dev),
            "team": torch.stack(team).to(dev), "dense": [torch.stack(v).to(dev) for v in zip(*dense)]}  # fmt: skip


def ahead(make):
    """Endless results of make(), in order, the next one made while the last one is used. Preparing the pictures takes a
    quarter of a step; done during the rests, the graphics card does not wait for it. One worker: same luck, same order."""
    with ThreadPoolExecutor(1) as worker:
        coming = worker.submit(make)
        while True:
            now, coming = coming.result(), worker.submit(make)
            yield now


def losses(net, b: dict, temporal: bool) -> torch.Tensor:
    state, total, n = None, 0.0, b["x"].shape[1]
    warm = WARM if temporal else 0
    for k in range(n):
        out = net(b["x"][:, k], b["motion"][:, k], state, temporal=temporal)
        state = out.memory
        if k < warm:
            continue
        part = [v[:, k] for v in b["dense"]]
        loss = dense_loss(out.local, *part)
        if temporal:
            loss = loss + dense_loss(out.fused, *part)
        for logits, want in (
            (out.screen, b["screen"][:, k]),
            (out.team, b["team"][:, k]),
        ):
            if bool((want >= 0).any()):
                loss = loss + F.cross_entropy(logits, want, ignore_index=-1)
        total = total + loss
    return total / (n - warm)


def train(a) -> None:
    gentle.begin("training the new Xonotic eyes")
    temporal = a.what == "temporal"
    torch.manual_seed(a.seed)
    torch.set_num_threads(gentle.threads())
    rng, dev = (
        np.random.default_rng(a.seed),
        "cuda" if torch.cuda.is_available() else "cpu",
    )
    clips = load(a.data)
    net = (
        KnowingVision(pretrained=True, big=a.big) if a.knowing else ArenaVision()
    ).to(dev)
    if a.start:
        net = load_eyes(torch.load(a.start, map_location=dev, weights_only=True)).to(
            dev
        )
    length, size = (STEP, 6) if temporal else (1, 32)
    pool = [(c, i) for c, clip in enumerate(clips) for i in sequences(clip, length)]
    full = np.array([any(clips[c]["boxes"][j] for j in range(i, i + length)) for c, i in pool])  # fmt: skip
    odds = np.where(full, 0.6 / max(1, full.sum()), 0.4 / max(1, (~full).sum()))
    odds /= odds.sum()
    steps = a.steps or max(20, sum(len(c["rows"]) for c in clips) // (size * (length - (WARM if temporal else 0))))  # fmt: skip
    rate_ = 6e-4 if temporal else 2e-3
    known = [p for n, p in net.named_parameters() if n.startswith("known.")]
    new = [p for n, p in net.named_parameters() if not n.startswith("known.")]
    groups = [{"params": new}] + (
        [{"params": known, "lr": rate_ / 10}] if known else []
    )
    opt = torch.optim.AdamW(groups, rate_, weight_decay=1e-3)
    whole = a.epochs * steps
    # a short start, then down in a half wave; a longer training than first planned may simply go on
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min(1, (k + 1) / (0.1 * whole + 1)) * (0.02 + 0.49 * (1 + math.cos(math.pi * min(1, k / whole)))))  # fmt: skip
    a.out.mkdir(parents=True, exist_ok=True)
    saved, first, breathe = a.out / f"{a.what}.training.pt", 0, gentle.Breather()
    mean = {k: v.detach().clone() for k, v in net.state_dict().items()}
    if saved.exists():
        s = torch.load(saved, map_location=dev, weights_only=True)
        net.load_state_dict(s["net"])
        opt.load_state_dict(s["opt"])
        sched.load_state_dict(s["sched"])
        mean, first = s["mean"], s["epoch"]
        rng = np.random.default_rng(a.seed + first)
    batches = ahead(
        lambda: batch(
            clips,
            [pool[i] for i in rng.choice(len(pool), size, p=odds)],
            length,
            rng,
            dev,
            a.strong,
        )  # fmt: skip
    )
    for e in range(first, a.epochs):
        if why := gentle.unsafe(*gentle.power()):
            raise SystemExit(f"stopped: {why}")
        net.train()
        total = 0.0
        for k in range(steps):
            b = next(batches)
            loss = losses(net, b, temporal)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            keep = min(0.998, 1 - 1 / (e * steps + k + 2))
            with torch.no_grad():
                for n, v in net.state_dict().items():
                    mean[n].mul_(keep).add_(v, alpha=1 - keep)
            total += float(loss.detach())
            breathe()
        tmp = saved.with_suffix(".tmp")
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(), "mean": mean, "epoch": e + 1}, tmp)  # fmt: skip
        tmp.replace(saved)
        print(json.dumps({"epoch": e + 1, "loss": round(total / steps, 4)}), flush=True)
    torch.save(mean, a.out / f"{a.what}.pt")


class OldEyes:
    """The first eyes, shown as if they were the new ones, so that the same check counts both on the same clips.
    They only say enemy or ally: `own` (our side) is set by the check. They do not judge the screen or the team."""

    def __init__(self, see):
        self.see, self.own = see, 0

    def __call__(self, x, motion, state, temporal=False):
        pic = ((x[0].permute(1, 2, 0) + 1) * 127.5).round().clamp(0, 255).to(torch.uint8).cpu().numpy()  # fmt: skip
        raw = torch.full((1, 7, GH, GW), -12.0)
        for f in self.see(pic):
            u, v = (
                min(GW - 1, max(0, int(f.x * GW))),
                min(GH - 1, max(0, int(f.y * GH))),
            )
            side = self.own if f.ally else 1 - self.own
            raw[0, 0, v, u], raw[0, 1 + side, v, u] = 4.0, 9.0
            place = torch.tensor([f.x * GW - u, f.y * GH - v, f.size * 0.25, f.size])
            raw[0, 3:, v, u] = torch.logit(place.clamp(1e-3, 1 - 1e-3))
        return Prediction(torch.zeros(1, 4), torch.zeros(1, 3), raw, raw, torch.zeros(1, 32, 12, 20))  # fmt: skip


def for_first_eyes(clips: list, out: Path) -> int:
    """The same pictures and boxes in the form eyes.py learns from, so that every pair of eyes has the same lessons."""
    out.mkdir(parents=True, exist_ok=True)
    kept = 0
    for c in clips:
        r, use = c["rows"], np.flatnonzero(c["rows"][:, GOOD] == 1)
        labels = [
            [[int(b[0] == r[i, TEAM]), *b[2:6]] for b in c["boxes"][i]] for i in use
        ]
        np.savez_compressed(out / f"{c['name']}.npz", pictures=c["pictures"][use], labels=np.array(json.dumps(labels)))  # fmt: skip
        kept += len(use)
    return kept


def rate(good: int, of: int) -> float | None:
    return round(good / of, 3) if of else None


def check(
    net, clips: list, temporal: bool, dev: str = "cpu", sure: float = 0.5
) -> dict:
    """Runs through every clip in order, as in a match. Only pictures whose boxes are usable are counted. Look at
    `enemies` and `allies` first: with only a few of them the other numbers say nothing."""
    said = {0: [0, 0], 1: [0, 0]}  # ally, enemy: right, said
    there = {0: [0, 0], 1: [0, 0]}  # found, there
    swapped = blind_ally = ally_mid = 0
    screen, team, old = [0, 0], [0, 0], isinstance(net, OldEyes)
    for clip in clips:
        r, state, mo = clip["rows"], None, motion(clip["rows"])
        for i, pic in enumerate(clip["pictures"]):
            if i and (r[i, STAMP] - r[i - 1, STAMP] > 0.25 or (r[i, SCREEN] == 0) != (r[i - 1, SCREEN] == 0)):  # fmt: skip
                state = None
            x = torch.from_numpy(pic.copy()).to(dev).permute(2, 0, 1)[None].float() / 127.5 - 1  # fmt: skip
            if old:
                net.own = int(r[i, TEAM])
            with torch.inference_mode():
                out = net(x, torch.from_numpy(mo[i : i + 1]).to(dev), state, temporal=temporal)  # fmt: skip
            state = out.memory
            if r[i, SCREEN] >= 0:
                screen[0] += int(out.screen[0].argmax()) == int(r[i, SCREEN])
                screen[1] += 1
            if r[i, SCREEN] != 0 or r[i, TEAM] > 1:
                continue
            own = int(r[i, TEAM])
            team[0] += int(out.team[0].argmax()) == own
            team[1] += 1
            if not r[i, GOOD]:
                continue
            found = [d for d in decode(out.fused[0].float().cpu(), own) or [] if d.confidence >= sure]  # fmt: skip
            left = [[int(b[0] != own), *b[2:], False] for b in clip["boxes"][i]]
            for d in sorted(found, key=lambda d: -d.confidence):
                enemy = int(d.enemy >= 0.5)
                hits = [b for b in left if not b[5] and b[1] - 0.02 <= d.x <= b[3] + 0.02 and b[2] - 0.03 <= d.y <= b[4] + 0.03]  # fmt: skip
                if not hits:
                    said[enemy][1] += d.h >= SMALLEST
                    continue
                b = min(hits, key=lambda b: math.hypot((b[1] + b[3]) / 2 - d.x, (b[2] + b[4]) / 2 - d.y))  # fmt: skip
                b[5] = True
                said[enemy][1] += 1
                if b[0] == enemy:
                    said[enemy][0] += 1
                    there[enemy][0] += b[4] - b[2] >= SMALLEST
                else:
                    swapped += 1
                    if b[0] == 0:
                        b[5] = "taken for an enemy"
            for b in left:
                if b[4] - b[2] < SMALLEST:
                    continue
                there[b[0]][1] += 1
                if (
                    b[0] == 0 and b[1] < 0.5 < b[3] and b[2] < 0.5 < b[4]
                ):  # in the middle: a shot would hit
                    ally_mid += 1
                    blind_ally += b[5] is not True
    return {"enemy_precision": rate(*said[1]), "enemy_recall": rate(*there[1]), "ally_precision": rate(*said[0]), "ally_recall": rate(*there[0]),
            "enemies": there[1][1], "allies": there[0][1], "wrong_side": swapped, "ally_in_the_middle_missed": [blind_ally, ally_mid],
            "screen_right": None if old else rate(*screen), "team_right": None if old else rate(*team)}  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("spatial", "temporal", "check", "for-first-eyes"))
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--start", type=Path)
    ap.add_argument("--model", type=Path)
    ap.add_argument("--knowing", action="store_true", help="start from a network that knows everyday pictures")  # fmt: skip
    ap.add_argument(
        "--big", action="store_true", help="with --knowing: look at twice the size"
    )
    ap.add_argument("--strong", action="store_true", help="zoom, contrast and colour strength vary a lot")  # fmt: skip
    ap.add_argument("--no-memory", action="store_true")
    ap.add_argument(
        "--old", action="store_true", help="the model is the first eyes (eyes.py)"
    )
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--steps", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if a.what == "for-first-eyes":
        print(json.dumps({"pictures": for_first_eyes(load(a.data), a.out)}))
        return 0
    if a.what != "check":
        train(a)
        return 0
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if a.old:
        sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
        from eyes import Eyes

        print(json.dumps(check(OldEyes(Eyes(a.model)), load(a.data), False, dev)))
        return 0
    net = (
        load_eyes(torch.load(a.model, map_location=dev, weights_only=True))
        .to(dev)
        .eval()
    )
    print(json.dumps(check(net, load(a.data), not a.no_memory, dev)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
