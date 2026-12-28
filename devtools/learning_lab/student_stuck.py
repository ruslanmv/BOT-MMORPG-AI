"""Student 2, wall eyes: one picture in, "will she be stuck at a wall within 2.5 s?" out. Taught automatically by the explorer's runs
(stuck_2s from learning_lab/video_features.py), examined on the OWNER's own marks of the eyes check (open / closed). Offline; on the GPU.

    python devtools/learning_lab/student_stuck.py --data .dev-data/datasets/genshin-walk --exam .dev-data/eyes_check --out .dev-data/learning-lab/student-stuck-1

Positives: stuck_2s; negatives: walking screen, not stuck, and she moved on the small map in the next 2 s. Every fifth run is never learned
from (held-out numbers). The exam: the eyes-check sheets cut into single pictures and the owner's page_marks.json ("c" closed, "o" open,
"?" left out); the same rule as looked_at.py is reported next to it: of the pictures the owner called closed / open, how many the
student calls closed / open. Nothing is approved by this.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[0] / "windows_pc")]
SIZE = (224, 126)


def lines(f: Path) -> list:
    return [
        json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()
    ]


def pic(im):
    return cv2.resize(
        cv2.cvtColor(im, cv2.COLOR_BGR2RGB), SIZE, interpolation=cv2.INTER_AREA
    )


def load(data: Path):
    x, y, hold = [], [], []
    runs = sorted(d for d in data.iterdir() if (d / "labels.jsonl").exists())
    for k, d in enumerate(runs):
        for r in lines(d / "labels.jsonl"):
            if r.get("stuck_2s"):
                lab = 1
            elif (r.get("walking_hud") or 0) >= 0.55 and (r.get("moved_2s") or 0) > 1.0:
                lab = 0
            else:
                continue
            im = cv2.imread(str(d / r["frame"]))
            if im is not None:
                x.append(pic(im))
                y.append(lab)
                hold.append(k % 5 == 4)
    return np.stack(x), np.array(y, np.float32), np.array(hold)


def exam(folder: Path):
    marks = json.loads((folder / "page_marks.json").read_text())
    pics, said = [], []
    for page, ans in marks.items():
        im = cv2.imread(str(folder / f"page_{int(page):02d}.jpg"))
        for n, a in enumerate(ans):
            if a not in "co":
                continue
            r, c = divmod(n, 2)
            pics.append(
                pic(im[3 + r * 366 : 363 + r * 366, 3 + c * 646 : 643 + c * 646])
            )
            said.append(a == "c")
    return np.stack(pics), np.array(said)


def net():
    from torch import nn

    def c(i, o):
        return [nn.Conv2d(i, o, 3, 2, 1), nn.GroupNorm(8, o), nn.SiLU()]

    return nn.Sequential(*c(3, 32), *c(32, 64), *c(64, 96), *c(96, 128), *c(128, 128), nn.AdaptiveAvgPool2d(1), nn.Flatten(),
                         nn.Dropout(0.3), nn.Linear(128, 1))  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--exam", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=15)
    a = ap.parse_args(argv)
    import gentle
    import torch
    from torch.nn import functional as F

    gentle.begin("student 2: wall eyes from the explorer's runs")
    torch.manual_seed(0)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    x, y, hold = load(a.data)
    tr, va = np.where(~hold)[0], np.where(hold)[0]
    pos = max(1.0, float((y[tr] == 0).sum() / max(1, (y[tr] == 1).sum())))
    m = net().to(dev)
    opt = torch.optim.AdamW(m.parameters(), 1e-3, weight_decay=1e-4)
    X = torch.tensor(x).permute(0, 3, 1, 2)

    def batch(idx, aug):
        b = X[idx].to(dev).float() / 127.5 - 1
        if aug:
            b = b * (
                0.7 + 0.6 * torch.rand(len(b), 1, 1, 1, device=dev)
            ) + 0.2 * torch.randn(len(b), 1, 1, 1, device=dev)
            flip = torch.rand(len(b), device=dev) < 0.5
            b[flip] = b[flip].flip(3)
        return b

    def predict(arr) -> np.ndarray:
        m.eval()
        out = []
        with torch.no_grad():
            T = torch.tensor(arr).permute(0, 3, 1, 2)
            for i in range(0, len(T), 256):
                out.append(
                    torch.sigmoid(m(T[i : i + 256].to(dev).float() / 127.5 - 1))
                    .cpu()
                    .numpy()[:, 0]
                )
        m.train()
        return np.concatenate(out)

    for ep in range(a.epochs):
        for i in range(0, len(tr), 128):
            idx = (
                np.random.permutation(tr)[:128]
                if False
                else tr[np.random.randint(0, len(tr), 128)]
            )
            loss = F.binary_cross_entropy_with_logits(m(batch(idx, True))[:, 0], torch.tensor(y[idx], device=dev), pos_weight=torch.tensor(pos, device=dev))  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
    p = predict(x[va])
    held = {"held_out_pictures": int(len(va)), "held_out_stuck": int(y[va].sum()),
            "stuck_found": round(float((p[y[va] == 1] > 0.5).mean()), 3) if y[va].sum() else None,
            "free_called_free": round(float((p[y[va] == 0] <= 0.5).mean()), 3)}  # fmt: skip
    ex, owner_closed = exam(a.exam)
    q = predict(ex) > 0.5
    report = {"pictures": int(len(y)), "stuck": int(y.sum()), **held, "exam_owner_closed": int(owner_closed.sum()),
              "exam_closed_right": int((q & owner_closed).sum()), "exam_owner_open": int((~owner_closed).sum()),
              "exam_open_right": int((~q & ~owner_closed).sum()), "device": dev}  # fmt: skip
    a.out.mkdir(parents=True, exist_ok=True)
    torch.save(m.state_dict(), a.out / "student_stuck.pt")
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
