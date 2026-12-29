"""The real test: every wall model, trained only on the OLD runs, scored on FRESH Genshin runs that no model has seen (recorded with
learning_lab/live_check_runs.py). Thresholds come from the old data at 6 % false alarms (the deployed eyes keep their own).
Offline, GPU; nothing steers.

    python devtools/learning_lab/fresh_test.py --old .dev-data/datasets/genshin-walk --fresh .dev-data/datasets/genshin-fresh \\
        --runs .dev-data/game_sessions --today .dev-data/outdoor_obstacles/way_eyes.pt --luanti <a6fd46b0 way_eyes.pt> --vpt H:/botmmo/basalt \\
        --out .dev-data/learning-lab/fresh-test
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    str(HERE.parents[0] / "outdoor_obstacles"),
    str(HERE.parents[0] / "windows_pc"),
]
import eyes_from_luanti as ef  # noqa: E402
import vpt_eyes as ve  # noqa: E402
import vpt_finetune as vf  # noqa: E402
import way_eyes as we  # noqa: E402


def everything(data: Path, runs: Path):
    """All usable pictures of a dataset, whatever their area (the fresh runs are new by construction)."""
    orig = ef.area_of
    ef.area_of = lambda r, n: (
        1
    )  # every run counts; nothing is held out inside one dataset
    try:
        x, y, *_ = ef.load(data, runs)
    finally:
        ef.area_of = orig
    return x, y


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for n in ("--old", "--fresh", "--runs", "--today", "--luanti", "--vpt", "--out"):
        ap.add_argument(n, type=Path, required=True)
    ap.add_argument("--alarms", type=float, default=0.06)
    a = ap.parse_args(argv)
    sys.path[:0] = [str(a.vpt / d) for d in ("pydeps", "stubs", "code", "code/basalt")]
    import gentle
    import student_stuck as s2

    gentle.begin("the real test: all wall models on fresh Genshin runs")
    dev = "cuda"
    xo, yo = everything(a.old, a.runs)
    xf, yf = everything(a.fresh, a.runs)
    Xo, Xf = ef.as_tensor(xo), ef.as_tensor(xf)
    report = {
        "old_pictures": int(len(yo)),
        "old_stuck": int(yo.sum()),
        "fresh_pictures": int(len(yf)),
        "fresh_stuck": int(yf.sum()),
    }

    def rate(name, p_old, p_fresh, limit=None):
        limit = we.limit_for(p_old, yo, a.alarms) if limit is None else limit
        r = we.numbers(p_fresh, yf, limit)
        report[name] = {
            "found": r["not_open_found"],
            "false": r["open_called_not_open"],
            "auc": r["auc"],
            "limit": round(float(limit), 3),
        }
        print(json.dumps({name: report[name]}), flush=True)

    today, today_limit, _ = we.load(a.today)
    rate(
        "deployed_eyes_own_limit",
        ef.deployed(today, Xo, dev),
        ef.deployed(today, Xf, dev),
        today_limit,
    )
    luanti, _, _ = we.load(a.luanti)
    rate("luanti_as_is", ef.scores(luanti[0], Xo, dev), ef.scores(luanti[0], Xf, dev))
    for name, trained in (
        ("vpt_frozen_pretrained", True),
        ("vpt_frozen_random", False),
    ):
        net = ve.vpt_net(a.vpt, trained)
        Fo, Ff = ve.features(net, Xo), ve.features(net, Xf)
        p = ve.head(Fo, yo, np.concatenate([Fo, Ff]))
        rate(name, p[: len(yo)], p[len(yo) :])
    both = torch.cat([Xo, Xf])
    p = vf.tune(
        ve.vpt_net(a.vpt, True),
        both,
        np.concatenate([yo, np.zeros(len(yf), yo.dtype)]),
        np.arange(len(yo)),
    )  # learns on old only
    rate("vpt_tuned_on_old", p[: len(yo)], p[len(yo) :])
    m2 = s2.net().to(dev)
    opt = torch.optim.AdamW(m2.parameters(), 1e-3, weight_decay=1e-4)
    small = torch.nn.functional.interpolate(
        both.float(), size=(s2.SIZE[1], s2.SIZE[0]), mode="area"
    )
    pos = torch.tensor(max(1.0, float((yo == 0).sum() / max(1, yo.sum()))), device=dev)
    for _ in range(15 * max(1, len(yo) // 128)):
        b = np.random.randint(0, len(yo), 128)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(m2(small[b].to(dev) / 127.5 - 1)[:, 0], torch.tensor(yo[b], dtype=torch.float32, device=dev), pos_weight=pos)  # fmt: skip
        opt.zero_grad()
        loss.backward()
        opt.step()
    m2.eval()
    with torch.no_grad():
        p2 = np.concatenate([torch.sigmoid(m2(small[i : i + 256].to(dev) / 127.5 - 1)).cpu().numpy()[:, 0] for i in range(0, len(small), 256)])  # fmt: skip
    rate("student2", p2[: len(yo)], p2[len(yo) :])
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
