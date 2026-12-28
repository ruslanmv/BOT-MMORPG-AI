"""The bar finder as a teacher: it proposes boxes round whole monsters, a person says yes or no, the network learns (README.md; dev only).

    python devtools/foes/teach.py propose --pictures <folder> --out <new folder> [--empty 200]
    python devtools/foes/teach.py sheet --out <folder>                     # numbered overviews to look at
    python devtools/foes/teach.py keep --out <folder> --yes 1-20,23 --no 21,22 --hidden 24
    python devtools/foes/teach.py write --out <folder>                     # labels.jsonl for enemy_eyes/eyes.py train

A box hangs under its bar and is measured in bar lengths (``DOWN``, ``WIDE``, ``HIGH``: a guess until ten real pictures were looked at).
``yes``: the monster is in the box. ``no``: no monster there, a picture without one. ``hidden``: there is something, not to be judged.
Whatever nobody looked at is left out. Pictures of one run get one place, so that a check is never done on places it learned from.
Everything stays under ``.dev-data`` on that computer."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from foes import tool  # noqa: E402

DOWN, WIDE, HIGH = (
    0.25,
    1.5,
    2.0,
)  # in bar lengths: gap under the bar, width and height of the monster
WORDS = ("yes", "no", "hidden")
ENDS = (".jpg", ".jpeg", ".png")


def body(bar, shape, down=DOWN, wide=WIDE, high=HIGH) -> list:
    """The box under a bar, shares of the picture, cut off at the edges."""
    H, W = shape[:2]
    x0, y0, x1, y1 = bar
    n, up = (x1 - x0), (x1 - x0) * W / H
    m, a = (x0 + x1) / 2, y1 + down * up
    return [
        round(float(np.clip(v, 0, 1)), 4)
        for v in (m - wide * n / 2, a, m + wide * n / 2, a + high * up)
    ]


def rows_of(out) -> list:
    return [
        json.loads(x)
        for x in (Path(out) / "proposals.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]


def numbers(text) -> set:
    out = set()
    for part in filter(None, (text or "").split(",")):
        a, _, b = part.partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


def private(out) -> None:
    if ".dev-data" not in Path(out).resolve().parts:
        raise SystemExit("--out must be under .dev-data: game pictures stay there")


def propose(a) -> dict:
    private(a.out)
    out, bars = Path(a.out), tool("enemy_eyes/healthbar.py")
    if (out / "proposals.jsonl").exists():
        raise SystemExit("there are proposals already; take a new folder")
    (out / "img").mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in Path(a.pictures).rglob("*") if p.suffix.lower() in ENDS)
    rows, empty = [], []
    for p in files:
        im = cv2.imread(str(p))
        if im is None:
            continue
        got = bars.find(im)
        (rows if got else empty).append((p, [body(b, im.shape) for b in got], got))
    step = max(1, len(empty) // max(1, a.empty))
    with (out / "proposals.jsonl").open("w", encoding="utf-8") as f:
        for n, (p, boxes, got) in enumerate(rows + empty[::step][: a.empty], 1):
            name = f"{n:05d}{p.suffix.lower()}"
            shutil.copyfile(p, out / "img" / name)
            f.write(
                json.dumps(
                    {
                        "n": n,
                        "img": name,
                        "place": p.parent.name,
                        "boxes": boxes,
                        "bars": [[float(v) for v in b] for b in got],
                    }
                )
                + "\n"
            )
    return {
        "pictures": len(files),
        "with_a_bar": len(rows),
        "without": min(len(empty[::step]), a.empty),
    }


def sheet(a) -> dict:
    rows, pages = rows_of(a.out), 0
    for k in range(0, len(rows), 12):
        page = np.zeros((4 * 288, 3 * 512, 3), np.uint8)
        for i, r in enumerate(rows[k : k + 12]):
            im = cv2.resize(
                cv2.imread(str(Path(a.out) / "img" / r["img"])),
                (512, 288),
                interpolation=cv2.INTER_AREA,
            )
            for x0, y0, x1, y1 in r["boxes"]:
                cv2.rectangle(
                    im,
                    (int(x0 * 512), int(y0 * 288)),
                    (int(x1 * 512), int(y1 * 288)),
                    (0, 255, 255),
                    1,
                )
            cv2.putText(im, str(r["n"]), (6, 24), 0, 0.8, (255, 255, 255), 2)
            page[i // 3 * 288 : i // 3 * 288 + 288, i % 3 * 512 : i % 3 * 512 + 512] = (
                im
            )
        pages += 1
        cv2.imwrite(str(Path(a.out) / f"sheet-{pages:02d}.png"), page)
    return {"pages": pages}


def said(out) -> dict:
    f = Path(out) / "said.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def keep(a) -> dict:
    d, known = said(a.out), {r["n"] for r in rows_of(a.out)}
    for w in WORDS:
        for n in sorted(numbers(getattr(a, w))):
            if n not in known:
                raise SystemExit(f"there is no picture {n}")
            d[str(n)] = w
    (Path(a.out) / "said.json").write_text(json.dumps(d, indent=0), encoding="utf-8")
    return {w: sum(v == w for v in d.values()) for w in WORDS}


def write(a) -> dict:
    d, rows = said(a.out), []
    for r in rows_of(a.out):
        w = d.get(str(r["n"]))
        if w is None or (w == "yes" and not r["boxes"]):
            continue
        rows.append({"img": r["img"], "place": r["place"], "boxes": r["boxes"] if w == "yes" else [], "unsure": r["boxes"] or [[0, 0, 1, 1]] if w == "hidden" else []})  # fmt: skip
    (Path(a.out) / "labels.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    return {
        "pictures": len(rows),
        "monsters": sum(len(r["boxes"]) for r in rows),
        "places": len({r["place"] for r in rows}),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (
        ("propose", propose),
        ("sheet", sheet),
        ("keep", keep),
        ("write", write),
    ):
        p = sub.add_parser(name)
        p.add_argument("--out", required=True)
        p.set_defaults(fn=fn)
        if name == "propose":
            p.add_argument("--pictures", required=True)
            p.add_argument("--empty", type=int, default=200)
        if name == "keep":
            for w in WORDS:
                p.add_argument(f"--{w}")
    a = ap.parse_args(argv)
    print(json.dumps(a.fn(a)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
