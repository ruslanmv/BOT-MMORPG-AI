"""Wall eyes for Genshin, started from the network that passed in Luanti (the command center, 2026-12-29: "START from these weights,
whole AREAS unseen, false alarms at most 10 % on them"). Offline, on the GPU; nothing steers, nothing is approved here.

    python devtools/learning_lab/eyes_from_luanti.py --data .dev-data/datasets/genshin-walk --runs .dev-data/game_sessions \\
        --luanti <way_eyes.pt a6fd46b0> --today .dev-data/outdoor_obstacles/way_eyes.pt --exam .dev-data/eyes_check \\
        --out .dev-data/learning-lab/eyes-from-luanti

Pictures: the feature dataset (learning_lab/video_features.py). "Not open ahead" = stuck_2s; "open" = walking screen and she got on
(moved_2s > 1). Areas (the explorer's area number in each run's summary): every fourth area, sorted, is never learned from. The
limit is set on the TRAINING areas at 10 % false alarms and then only applied to the unseen areas. Compared there: the Luanti start
as it is, today's eyes as they are, the fine-tuned network, and student 2 (one picture, learning_lab/student_stuck.py) trained on
the same areas. The owner's eyes-check marks are reported once at the end and choose nothing; marked pictures from runs of the
training areas are left out.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parents[0] / "outdoor_obstacles"),
    str(HERE.parents[0] / "windows_pc"),
    str(HERE),
]
import way_eyes as we  # noqa: E402

AHEAD = we.WAYS.index(0)
BIG = (
    320,
    180,
)  # pictures are kept this size; each network gets its own (the Luanti one was trained --wide 320, today's 256)


def fit(xb: torch.Tensor, wide: int) -> torch.Tensor:
    if xb.shape[-1] == wide:
        return xb
    return torch.nn.functional.interpolate(
        xb.float(), size=(wide * 9 // 16, wide), mode="area"
    )


def lines(f: Path) -> list:
    return [
        json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()
    ]


def area_of(runs: Path, name: str):
    """The run's area, or None when it cannot be trusted: a teleport that worked means the last line names the NEW area while the
    pictures were taken in the old one (ChatGPT's review, 2026-12-29: 8 of 41 runs). None runs are used neither to learn nor to test."""
    try:
        last = json.loads(
            (runs / name / "log.txt")
            .read_text(encoding="utf-8", errors="replace")
            .strip()
            .splitlines()[-1]
        )
        if (last.get("teleports") or {}).get("worked"):
            return None
        return last.get("area")
    except (OSError, ValueError, IndexError, AttributeError):
        return None


def split(areas: dict) -> set:
    """Test areas: every fourth known area, sorted (used only at the end)."""
    known = sorted({a for a in areas.values() if a is not None})
    return set(known[3::4])


def calibration(areas: dict) -> set:
    """Calibration areas (the threshold is set here, at a 6 % false-alarm target), apart from the test areas."""
    known = sorted({a for a in areas.values() if a is not None})
    return set(known[1::4])


def load(data: Path, runs: Path):
    x, y, unseen, names, calib = [], [], [], [], []
    dirs = sorted(d for d in data.iterdir() if (d / "labels.jsonl").exists())
    areas = {d.name: area_of(runs, d.name) for d in dirs}
    held, cal = split(areas), calibration(areas)
    for d in dirs:
        if areas[d.name] is None:
            continue  # area not to be trusted: neither learned from nor tested
        for r in lines(d / "labels.jsonl"):
            if r.get("stuck_2s"):
                lab = 1
            elif (r.get("walking_hud") or 0) >= 0.55 and (r.get("moved_2s") or 0) > 1.0:
                lab = 0
            else:
                continue
            im = cv2.imread(str(d / r["frame"]))
            if im is None:
                continue
            x.append(
                cv2.resize(
                    cv2.cvtColor(im, cv2.COLOR_BGR2RGB),
                    BIG,
                    interpolation=cv2.INTER_AREA,
                )
            )
            y.append(lab)
            unseen.append(areas[d.name] in held)
            calib.append(areas[d.name] in cal)
            names.append(d.name)
    return (
        np.stack(x),
        np.array(y),
        np.array(unseen),
        names,
        held,
        areas,
        np.array(calib),
        cal,
    )


def as_tensor(x: np.ndarray) -> torch.Tensor:
    return torch.tensor(x).permute(0, 3, 1, 2).contiguous()


def scores(model, X: torch.Tensor, dev) -> np.ndarray:
    model.eval().to(dev)
    out = []
    with torch.no_grad():
        for i in range(0, len(X), 128):
            out.append(
                torch.sigmoid(model(fit(X[i : i + 128], model.wide).to(dev)))[:, AHEAD]
                .cpu()
                .numpy()
            )
    return np.concatenate(out)


def deployed(nets, X: torch.Tensor, dev) -> np.ndarray:
    """What advice.py says for straight ahead: every network and its mirror picture, averaged (mirroring keeps ahead ahead)."""
    out = []
    with torch.no_grad():
        for i in range(0, len(X), 64):
            ps = []
            for m in nets:
                m.eval().to(dev)
                y = fit(X[i : i + 64], m.wide).to(dev)
                ps += [
                    torch.sigmoid(m(y))[:, AHEAD],
                    torch.sigmoid(m(y.flip(3)))[:, AHEAD],
                ]
            out.append(torch.stack(ps).mean(0).cpu().numpy())
    return np.concatenate(out)


def fine_tune(start: Path, X, y, dev, epochs: int, seed: int = 0):
    nets, _, _ = we.load(start)
    m = nets[0].to(dev).train()
    torch.manual_seed(seed)
    g = torch.Generator().manual_seed(seed)
    opt = torch.optim.AdamW(m.parameters(), 3e-4, weight_decay=1e-4)
    pos = torch.tensor(
        max(1.0, float((y == 0).sum() / max(1, (y == 1).sum()))), device=dev
    )
    ways = torch.full((len(X),), AHEAD, dtype=torch.long)
    for _ in range(epochs):
        order = torch.randperm(len(X), generator=g)
        for i in range(0, len(X), 64):
            idx = order[i : i + 64]
            xb, wb = we.varied(fit(X[idx], m.wide), ways[idx], g)
            out = m(xb.to(dev))
            logit = out[torch.arange(len(idx)), wb.to(dev)]
            loss = torch.nn.functional.binary_cross_entropy_with_logits(logit, torch.tensor(y[idx.numpy()], dtype=torch.float32, device=dev), pos_weight=pos)  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
    return m.eval()


def exam(folder: Path, trained_runs: set):
    marks = json.loads((folder / "page_marks.json").read_text())
    rows = json.loads((folder / "key.json").read_text())["rows"]
    pics, closed, k = [], [], 0
    for page in sorted(marks, key=int):
        im = cv2.imread(str(folder / f"page_{int(page):02d}.jpg"))
        for n, a in enumerate(marks[page]):
            run = Path(rows[k]["run"]).stem if k < len(rows) else ""
            k += 1
            if a not in "co" or run in trained_runs:
                continue
            r, c = divmod(n, 2)
            cell = im[3 + r * 366 : 363 + r * 366, 3 + c * 646 : 643 + c * 646]
            pics.append(
                cv2.resize(
                    cv2.cvtColor(cell, cv2.COLOR_BGR2RGB),
                    BIG,
                    interpolation=cv2.INTER_AREA,
                )
            )
            closed.append(a == "c")
    return (np.stack(pics), np.array(closed)) if pics else (None, None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--luanti", type=Path, required=True)
    ap.add_argument("--today", type=Path, required=True)
    ap.add_argument("--exam", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument(
        "--alarms",
        type=float,
        default=0.06,
        help="false-alarm target on the calibration areas",
    )
    a = ap.parse_args(argv)
    import gentle

    gentle.begin("wall eyes from the Luanti start, areas kept unseen")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    x, y, unseen, names, held, areas, calib, cal = load(a.data, a.runs)
    X = as_tensor(x)
    va = unseen
    ca = calib & ~unseen
    tr = ~unseen & ~calib
    trained_runs = {n for n, u in zip(names, unseen) if not u}
    report = {"pictures": int(len(y)), "stuck": int(y.sum()), "areas_unseen": sorted(held), "areas_calibration": sorted(cal),
              "runs_left_out_area_unknown": sum(v is None for v in areas.values()), "calibration_pictures": int(ca.sum()),
              "calibration_stuck": int(y[ca].sum()), "unseen_pictures": int(va.sum()), "unseen_stuck": int(y[va].sum()), "device": dev}  # fmt: skip

    def rate(name, p, fixed=None):
        limit = we.limit_for(p[ca], y[ca], a.alarms) if fixed is None else fixed
        report[name] = we.numbers(p[va], y[va], limit) | {"limit": round(float(limit), 3), "limit_from": "calibration areas" if fixed is None else "its own"}  # fmt: skip
        return limit

    luanti_nets, _, _ = we.load(a.luanti)
    today_nets, today_limit, _ = we.load(a.today)
    rate("luanti_as_is", scores(luanti_nets[0], X, dev))
    rate("today_as_is", scores(today_nets[0], X, dev))
    p_dep = deployed(today_nets, X, dev)
    rate(
        "today_deployed_own_limit", p_dep, fixed=today_limit
    )  # all networks + mirror, its own operating threshold
    rate("today_deployed_recalibrated", p_dep)
    tuned = fine_tune(a.luanti, X[torch.tensor(tr)], y[tr], dev, a.epochs)
    lim = rate("luanti_fine_tuned", scores(tuned, X, dev))
    import student_stuck as s2

    m2 = s2.net().to(dev)
    opt = torch.optim.AdamW(m2.parameters(), 1e-3, weight_decay=1e-4)
    small = torch.nn.functional.interpolate(
        X.float(), size=(s2.SIZE[1], s2.SIZE[0]), mode="area"
    )
    idx_tr = np.where(tr)[0]
    pos = torch.tensor(
        max(1.0, float((y[tr] == 0).sum() / max(1, y[tr].sum()))), device=dev
    )
    for _ in range(15):
        for _ in range(0, len(idx_tr), 128):
            b = idx_tr[np.random.randint(0, len(idx_tr), 128)]
            out = m2(small[b].to(dev) / 127.5 - 1)[:, 0]
            loss = torch.nn.functional.binary_cross_entropy_with_logits(out, torch.tensor(y[b], dtype=torch.float32, device=dev), pos_weight=pos)  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
    m2.eval()
    with torch.no_grad():
        p2 = np.concatenate([torch.sigmoid(m2(small[i : i + 256].to(dev) / 127.5 - 1)).cpu().numpy()[:, 0] for i in range(0, len(small), 256)])  # fmt: skip
    rate("student2_same_areas", p2)
    a.out.mkdir(parents=True, exist_ok=True)
    torch.save({"state": tuned.cpu().state_dict(), "settings": {"wide": tuned.wide, "from": str(a.luanti)}, "limit": lim, "blind": None}, a.out / "eyes_from_luanti.pt")  # fmt: skip
    if a.exam and (a.exam / "page_marks.json").exists():
        ex, closed = exam(a.exam, trained_runs)
        if ex is not None:
            Ex = as_tensor(ex)
            for name, net, limit in (("today_as_is", today_nets[0], report["today_as_is"]["limit"]), ("luanti_fine_tuned", tuned, lim)):  # fmt: skip
                q = scores(net, Ex, dev) > limit
                report["owner_marks_" + name] = {"closed": int(closed.sum()), "closed_right": int((q & closed).sum()), "open": int((~closed).sum()), "open_right": int((~q & ~closed).sum())}  # fmt: skip
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
