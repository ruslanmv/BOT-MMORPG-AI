"""Did the way eyes warn before real climbs? Test areas only, numbers only (the check of 2026-12-28 08:40, an explanation, not a test).

    python devtools/outdoor_map/night/eyes_before_climbs.py --runs .dev-data/game_sessions --home .dev-data/outdoor_obstacles

Result on 2026-12-28: 55 climbs in areas 11/15/20; 0-5 s before a climb 58.7 % of pictures called closed, otherwise 5.3 %;
51 of 55 climbs had a 'closed' call in the 10 s before, median 4.7 s ahead. torch threads 4 (24 threads were twice as slow).
"""

from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "devtools" / "outdoor_obstacles"))


def main(argv=None) -> int:
    import genshin_train as gt
    import way_eyes as we

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", required=True, type=Path)
    ap.add_argument("--home", required=True, type=Path)
    a = ap.parse_args(argv)
    torch.set_num_threads(4)
    test = set(json.loads((a.home / "split.json").read_text())["test"])
    rows = [r for r in gt.runs(a.runs) if r["area"] in test]
    models, limit, _ = we.load(a.home / "way_eyes.pt")
    x, way, _ = gt.load(rows, max(m.wide for m in models))
    closed = we.together(models, x, way) >= limit
    rec = {r: sorted(int(re.findall(r"not_walking_(\d+)\.jpg", f)[0]) for f in glob.glob(str(a.runs / r / "not_walking_*.jpg"))) for r in {r["run"] for r in rows}}  # fmt: skip
    before, other, leads = [], [], []
    for i, r in enumerate(rows):
        (before if any(0 <= c - r["t"] <= 5 for c in rec[r["run"]]) else other).append(
            bool(closed[i])
        )
    for run, cs in rec.items():
        pics = [
            (rows[i]["t"], bool(closed[i]))
            for i in range(len(rows))
            if rows[i]["run"] == run
        ]
        for c in cs:
            w = [c - t for t, cl in pics if cl and 0 <= c - t <= 10]
            if w:
                leads.append(max(w))
    print(json.dumps({"climbs": sum(map(len, rec.values())), "closed_before": round(float(np.mean(before)), 3) if before else None,  # fmt: skip
                      "closed_otherwise": round(float(np.mean(other)), 3), "warned": len(leads), "median_lead_s": float(np.median(leads)) if leads else None}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
