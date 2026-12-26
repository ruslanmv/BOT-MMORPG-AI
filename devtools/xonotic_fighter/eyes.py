"""The fighter's learned eyes: where are enemies and allies in the picture? (dev only)

  python devtools/xonotic_fighter/eyes.py train --data <folder> --out <folder>
  python devtools/xonotic_fighter/eyes.py check --data <other maps> --model <folder>/eyes.pt

The picture is cut into 40 x 23 squares. For every square the network says nothing, enemy or ally, and how tall the fighter
is. Labels come from the game's own code in training matches (record.py). The check is on arenas it never saw."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import fighter as fr  # noqa: E402
import gentle  # noqa: E402

GX, GY = 40, 23
SMALLEST = (
    0.03  # of the picture's height: smaller fighters are neither asked for nor counted
)


def target(boxes: list):
    """(class, height) for every square: the squares around the middle of a fighter; nearer fighters win."""
    import numpy as np

    kind, tall = np.zeros((GY, GX), np.int64), np.zeros((GY, GX), np.float32)
    for ally, left, top, right, bottom in sorted(boxes, key=lambda b: b[4] - b[2]):
        h, cx, cy = bottom - top, (left + right) / 2, (top + bottom) / 2
        small = h < SMALLEST
        rx, ry = max(0.5, (right - left) * GX / 4), max(0.5, h * GY / 4)
        for y in range(max(0, int(cy * GY - ry)), min(GY, int(cy * GY + ry) + 1)):
            for x in range(max(0, int(cx * GX - rx)), min(GX, int(cx * GX + rx) + 1)):
                kind[y, x] = -100 if small else 1 + int(ally)
                tall[y, x] = 0 if small else h
    return kind, tall


def make_net():
    import torch
    from torch import nn

    def c(i, o, s=1):
        return nn.Sequential(nn.Conv2d(i, o, 3, s, 1), nn.GroupNorm(8, o), nn.SiLU())

    class Eyes(nn.Module):
        def __init__(self):
            super().__init__()
            self.a = nn.Sequential(c(3, 32, 2), c(32, 48, 2), c(48, 48), c(48, 96, 2), c(96, 96))  # fmt: skip
            self.b = nn.Sequential(c(96, 160, 2), c(160, 160), c(160, 192, 2), c(192, 160))  # fmt: skip
            self.out = nn.Sequential(c(256 + 160, 96), nn.Conv2d(96, 4, 1))

        def forward(self, x):
            a = self.a(x)
            deep = self.b(a)
            b = nn.functional.interpolate(deep, a.shape[2:], mode="bilinear", align_corners=False)  # fmt: skip
            # the whole picture in one line: which team are we? (the weapon and the edges have its colour)
            all_ = deep.mean((2, 3), keepdim=True).expand(-1, -1, *a.shape[2:])
            return self.out(torch.cat([a, b, all_], 1))

    return Eyes()


def vary(picture, boxes: list, rng):
    """Zoom in up to 1.6 times and shift; and sometimes swap red and blue: then it is the other team's match."""
    import numpy as np

    h, w = picture.shape[:2]
    if rng.random() < 0.5:
        z = rng.uniform(1.0, 1.6)
        ch, cw = int(h / z), int(w / z)
        y0, x0 = int(rng.integers(0, h - ch + 1)), int(rng.integers(0, w - cw + 1))
        ys, xs = y0 + (np.arange(h) * ch // h), x0 + (np.arange(w) * cw // w)
        picture, moved = picture[ys][:, xs], []
        for ally, left, top, right, bottom in boxes:
            b = [(left * w - x0) / cw, (top * h - y0) / ch, (right * w - x0) / cw, (bottom * h - y0) / ch]  # fmt: skip
            if 0 < (b[0] + b[2]) / 2 < 1 and 0 < (b[1] + b[3]) / 2 < 1:
                moved.append([ally, *(min(1.0, max(0.0, v)) for v in b)])
        boxes = moved
    if rng.random() < 0.5:
        picture = picture[:, :, ::-1]
    return picture, boxes


def focal(o, y, weight, gamma: float = 2.0):
    """Cross entropy that looks away from what is already easy: nearly all squares are empty."""
    import torch
    from torch.nn import functional as F

    ce = F.cross_entropy(o, y, weight, reduction="none", ignore_index=-100)
    sure = o.detach().softmax(1).gather(1, y.clamp(min=0)[:, None])[:, 0]
    return ((1 - sure) ** gamma * ce).sum() / torch.clamp((y > 0).sum(), min=8)


def load(folder: Path) -> tuple:
    import numpy as np

    pics, boxes = [], []
    for f in sorted(Path(folder).glob("*.npz")):
        with np.load(f, allow_pickle=False) as z:
            pics.append(z["pictures"])
            boxes += json.loads(str(z["labels"]))
    return np.concatenate(pics), boxes


def fighters(kind, tall, sure: float = 0.5) -> list:
    """Fighters from the squares: the surest square of each group, with the middle weighted over its neighbours."""
    import numpy as np

    kind, out = kind.copy(), []
    for _ in range(8):
        who = kind[1:].max(0)
        y, x = np.unravel_index(int(who.argmax()), who.shape)
        if who[y, x] < sure:
            break
        h = float(tall[y, x])
        rx, ry = max(1, round(h * GY / 3 * 0.6)), max(1, round(h * GY / 3))
        for _ in range(3):  # move to the middle of the fighter before counting it
            ys, xs = slice(max(0, y - ry), y + ry + 1), slice(max(0, x - rx), x + rx + 1)  # fmt: skip
            part = who[ys, xs]
            gy, gx = np.mgrid[ys.start : ys.start + part.shape[0], xs.start : xs.start + part.shape[1]]  # fmt: skip
            y, x = round(float((gy * part).sum() / part.sum())), round(float((gx * part).sum() / part.sum()))  # fmt: skip
        ally = kind[2, ys, xs].sum() > kind[1, ys, xs].sum()
        out.append(fr.Seen(bool(ally), float(((gx + 0.5) * part).sum() / part.sum() / GX), float(((gy + 0.5) * part).sum() / part.sum() / GY), h))  # fmt: skip
        kind[1:, ys, xs] = 0
    return out


class Eyes:
    def __init__(self, path: Path, dev: str | None = None):
        import torch

        self.t = torch
        self.dev = dev or ("cuda" if torch.cuda.is_available() else "cpu")
        self.net = make_net().to(self.dev).eval()
        self.net.load_state_dict(torch.load(path, map_location=self.dev, weights_only=True))  # fmt: skip

    def __call__(self, picture) -> list:
        with self.t.no_grad():
            x = self.t.from_numpy(picture.copy()).to(self.dev).permute(2, 0, 1)[None].float() / 127.5 - 1  # fmt: skip
            o = self.net(x)[0].cpu()
        return fighters(o[:3].softmax(0).numpy(), o[3].clamp(0, 1).numpy())


def score(eyes, pics, boxes) -> dict:
    """Found enemies and allies, wrong side, and things that are not there. Fighters smaller than SMALLEST are left out."""
    n = {"enemy": [0, 0], "ally": [0, 0]}
    swapped = ghosts = said = 0
    for p, bs in zip(pics, boxes):
        seen, free = eyes(p), [dict(b=b, hit=False) for b in bs]
        for s in seen:
            said += 1
            near = [f for f in free if not f["hit"] and f["b"][1] - 0.03 <= s.x <= f["b"][3] + 0.03
                    and f["b"][2] - 0.05 <= s.y <= f["b"][4] + 0.05]  # fmt: skip
            if not near:
                ghosts += 1
                continue
            f = max(near, key=lambda f: f["b"][4] - f["b"][2])
            f["hit"] = True
            if bool(f["b"][0]) != s.ally:
                swapped += 1
                f["hit"] = "wrong"
        for f in free:
            if f["b"][4] - f["b"][2] >= SMALLEST:
                k = n["ally" if f["b"][0] else "enemy"]
                k[1] += 1
                k[0] += f["hit"] is True
    return {"enemies_found": n["enemy"], "allies_found": n["ally"], "wrong_side": swapped, "nothing_there": ghosts, "said": said}  # fmt: skip


def train(a) -> None:
    import numpy as np
    import torch
    from torch.nn import functional as F

    gentle.begin("training the fighter's eyes")
    if why := gentle.unsafe(*gentle.power()):
        raise SystemExit(f"stopped: {why}")
    torch.manual_seed(0)
    torch.set_num_threads(gentle.threads())
    pics, boxes = load(a.data)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    net, rng = make_net().to(dev), np.random.default_rng(0)
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=1e-3)
    steps = a.epochs * (len(pics) // 32)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 1.5e-3, steps)
    # half of what it sees has a fighter in it, however rare they are in the matches
    has = np.array([bool(b) for b in boxes])
    odds = np.where(has, 0.5 / max(1, has.sum()), 0.5 / max(1, (~has).sum()))
    odds /= odds.sum()
    mean = {k: v.detach().clone() for k, v in net.state_dict().items()}
    weight, breathe = torch.tensor([0.3, 2.0, 2.0], device=dev), gentle.Breather()
    for e in range(a.epochs):
        order, total = rng.choice(len(pics), len(pics), p=odds), 0.0
        for i in range(len(pics) // 32):
            k = order[i * 32 : i * 32 + 32]
            shown = [vary(pics[n], boxes[n], rng) for n in k]
            x = torch.from_numpy(np.stack([p for p, _ in shown])).to(dev).permute(0, 3, 1, 2).float() / 127.5 - 1  # fmt: skip
            y, h = (torch.from_numpy(np.stack(v)).to(dev) for v in zip(*(target(b) for _, b in shown)))  # fmt: skip
            if rng.random() < 0.5:
                x, y, h = x.flip(3), y.flip(2), h.flip(2)
            x = x * (0.7 + 0.6 * torch.rand(len(x), 1, 1, 1, device=dev)) + 0.2 * torch.randn(len(x), 1, 1, 1, device=dev)  # fmt: skip
            o = net(x)
            loss = focal(o[:, :3], y, weight) + 2 * F.smooth_l1_loss(o[:, 3][y > 0], h[y > 0], beta=0.05, reduction="sum") / max(1, int((y > 0).sum()))  # fmt: skip
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            keep = min(0.998, 1 - 1 / (e * (len(pics) // 32) + i + 2))
            for (
                n,
                v,
            ) in (
                net.state_dict().items()
            ):  # the average of the last steps is steadier than the last step
                mean[n].mul_(keep).add_(v, alpha=1 - keep)
            total += float(loss.detach())
            breathe()
        print(json.dumps({"epoch": e + 1, "loss": round(total / max(1, len(pics) // 32), 4)}), flush=True)  # fmt: skip
    a.out.mkdir(parents=True, exist_ok=True)
    torch.save(mean, a.out / "eyes.pt")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="do", required=True)
    t = sub.add_parser("train")
    t.add_argument("--data", type=Path, required=True)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--epochs", type=int, default=12)
    c = sub.add_parser("check")
    c.add_argument("--data", type=Path, required=True)
    c.add_argument("--model", type=Path, required=True)
    a = ap.parse_args()
    if a.do == "train":
        train(a)
    else:
        print(json.dumps(score(Eyes(a.model), *load(a.data))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
