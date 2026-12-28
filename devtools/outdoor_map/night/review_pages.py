"""Numbered pages for a person to check, from the PC's own saved pictures (2026-12-28). Pictures stay on the PC.

    python devtools/outdoor_map/night/review_pages.py levels --frames .dev-data/bar_check/cand_bar --out .dev-data/level_check
    python devtools/outdoor_map/night/review_pages.py panels --runs .dev-data/game_sessions --out .dev-data/panel_check

levels: enemy bars (healthbar.find) -> the "Lv." strip (survival/levels.crop) -> RapidOCR (run with .dev-data/venv-ocr python)
-> readings.json + pages with the reader's guess. The owner confirmed all 22 readings on 2026-12-28 (48 unread = no fight).
panels: F panels under <run>/prompts, near-duplicates dropped -> panels.json + pages with the finder's label (item/chest/other).
Then: copy them into item/ chest/ other/ by the owner's answers and run outdoor_map/prompts.py check.
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [
    str(ROOT / "devtools" / d) for d in ("survival", "enemy_eyes", "outdoor_map")
]


def pages(tiles, out: Path, name: str, per: int, cols: int) -> int:
    for s in range(0, len(tiles), per):
        part = tiles[s : s + per]
        part += [np.full_like(tiles[0], 255)] * (-len(part) % cols)
        cv2.imwrite(str(out / f"{name}{s // per + 1}.png"), np.vstack([np.hstack(part[r : r + cols]) for r in range(0, len(part), cols)]))  # fmt: skip
    return (len(tiles) + per - 1) // per


def levels(frames: Path, out: Path) -> dict:
    import healthbar
    import levels as lv
    from rapidocr_onnxruntime import RapidOCR

    ocr, items, tiles = RapidOCR(intra_op_num_threads=2), [], []
    for f in sorted(frames.glob("*.png")):
        full = cv2.imread(str(f))
        for b in healthbar.find(cv2.resize(full, (1280, 720))):
            c = lv.crop(full, b)
            if c is None or c.size == 0:
                continue
            big = cv2.resize(c, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
            r, _ = ocr(big)
            text = " ".join(t for _, t, s in (r or []) if float(s) > 0.5)
            items.append(
                {
                    "file": f.name,
                    "bar": [round(v, 4) for v in b],
                    "text": text,
                    "level": lv.parse(text),
                }
            )
            t = np.full((130, 380, 3), 255, np.uint8)
            cc = cv2.resize(big, (360, max(1, int(360 * big.shape[0] / big.shape[1]))))[
                :90
            ]
            t[36 : 36 + cc.shape[0], 10 : 10 + cc.shape[1]] = cc
            cv2.putText(t, f"#{len(items) - 1}   reader: {items[-1]['level'] or '?'}", (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)  # fmt: skip
            tiles.append(t)
    (out / "readings.json").write_text(json.dumps(items, indent=1))
    return {"crops": len(items), "read": sum(1 for i in items if i["level"]), "pages": pages(tiles, out, "levels_page", 24, 3) if tiles else 0}  # fmt: skip


def panels(runs: Path, out: Path) -> dict:
    import detect

    kinds = detect.load_kinds(runs / "prompt_kinds")
    keep, seen = [], []
    for f in sorted(glob.glob(str(runs / "*" / "prompts" / "*.png"))):
        if Path(f).name.startswith("find_"):
            continue
        im = cv2.imread(f)
        if im is None:
            continue
        small = cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (48, 12)).astype(
            np.float32
        )
        if any(np.abs(small - s).mean() < 6 for s in seen):
            continue
        seen.append(small)
        keep.append((f, detect.prompt_kind(im, kinds) or "other", im))
    tiles = []
    for i, (_, k, im) in enumerate(keep):
        t = np.full((70, 520, 3), 255, np.uint8)
        c = cv2.resize(im, (400, int(400 * im.shape[0] / im.shape[1])))[:50]
        t[18 : 18 + c.shape[0], 110 : 110 + c.shape[1]] = c
        cv2.putText(t, f"#{i}", (4, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
        cv2.putText(t, k, (4, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 200), 1)
        tiles.append(t)
    (out / "panels.json").write_text(json.dumps([{"n": i, "file": f, "finder": k} for i, (f, k, _) in enumerate(keep)], indent=1))  # fmt: skip
    return {
        "different": len(keep),
        "pages": pages(tiles, out, "panels_page", 40, 2) if tiles else 0,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("levels", "panels"))
    ap.add_argument("--frames", type=Path)
    ap.add_argument("--runs", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    print(
        json.dumps(
            levels(a.frames, a.out) if a.what == "levels" else panels(a.runs, a.out)
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
