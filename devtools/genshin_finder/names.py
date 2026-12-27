"""Which item is it? Reads the name in a saved prompt row and answers with one item of our list, or nothing (NAMES_RULE.md).

    python devtools/genshin_finder/names.py read <folder with rows>
    python devtools/genshin_finder/names.py fill <map>.finds.jsonl --area <map>      # only after the check has passed
    python devtools/genshin_finder/names.py check <folder with rows> --truth truth.json      # {"00123.png": "Sweet Flower", "00140.png": null}

Needs rapidocr-onnxruntime (Apache-2.0, runs on the CPU, no internet): pip install rapidocr-onnxruntime==1.4.4. Pictures stay on this PC.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from finder import PRIVATE, Places, items  # noqa: E402

LIKE, AHEAD = (
    0.86,
    0.06,
)  # how alike the text must be, and how much better than the second item
TEXT_X = 34  # the key itself ends here in a saved row


def letters(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[x×]\s*\d+\s*$", "", s.strip())  # "x3" behind the name
    return re.sub(r"[^a-z0-9]", "", s)


@lru_cache(maxsize=1)
def known() -> dict:
    return {letters(n): n for n, x in items().items() if x["outside"] and letters(n)}


def item_of(text: str):
    """The one item this text can be, or None: unknown, cut off, or two items are about as likely."""
    q = letters(text)
    if len(q) < 3:
        return None
    if q in known():
        return known()[q]
    s = sorted(((difflib.SequenceMatcher(None, q, k, autojunk=False).ratio(), k) for k in known()), reverse=True)[:2]  # fmt: skip
    (a, best), (b, _) = s
    if a < LIKE or a - b < AHEAD or abs(len(q) - len(best)) > max(1, len(best) // 8):
        return None
    return known()[best]


@lru_cache(maxsize=1)
def reader():
    from rapidocr_onnxruntime import RapidOCR

    # without these two it enlarges a small row five times and needs 0.7 s instead of 0.07
    return RapidOCR(
        intra_op_num_threads=1, det_limit_side_len=144, det_limit_type="min"
    )


def text_of(row) -> str:
    """All text in one row, left to right."""
    import cv2

    big = cv2.resize(row[:, TEXT_X:], None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    got, _ = reader()(big)
    mid = big.shape[0] / 2
    parts = [(min(p[0] for p in box), t) for box, t, _ in got or [] if abs(sum(p[1] for p in box) / 4 - mid) < big.shape[0] * 0.25]  # fmt: skip
    return " ".join(t for _, t in sorted(parts))


def name(row) -> tuple:
    t = text_of(row)
    return item_of(t), t


def score(pairs) -> dict:
    """``pairs``: (truth or None, answer or None)."""
    it = [(t, a) for t, a in pairs if t]
    other = [a for t, a in pairs if not t]
    right, wrong = sum(t == a for t, a in it), sum(a is not None and t != a for t, a in it)  # fmt: skip
    out = {"item_rows": len(it), "right": right, "wrong_name": wrong, "no_name": len(it) - right - wrong,
           "other_rows": len(other), "others_named": sum(a is not None for a in other)}  # fmt: skip
    n = max(1, len(it))
    out["pass"] = right >= 0.9 * n and wrong <= 0.01 * n and not out["others_named"]
    return out


def version() -> str:
    """This reader and this list: a passed check belongs to exactly these."""
    here = Path(__file__).resolve()
    return hashlib.sha256(here.read_bytes() + here.with_name("items.json").read_bytes()).hexdigest()[:16]  # fmt: skip


def passed(folder=PRIVATE) -> bool:
    try:
        d = json.loads(
            (Path(folder) / "names_checked.json").read_text(encoding="utf-8")
        )
        return d["version"] == version() and d["pass"] is True and d["enough"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def fill(finds, area: str, places: Places, read=None, runs=None) -> dict:
    """Names the explorer's finds and remembers them in Places. Finds without a picture or a sure name stay as they are."""
    import cv2

    finds = Path(finds)
    # a row is named "<run folder>/prompts/<file>"; the runs lie beside the map, or the map lies inside its run
    where = [Path(runs)] if runs else [finds.parent, finds.parent.parent]

    def picture(row):
        file = next((w / row for w in where if (w / row).is_file()), None) if row else None  # fmt: skip
        return None if file is None else cv2.imread(str(file))

    n = {"finds": 0, "named": 0, "no_picture": 0, "no_name": 0}
    for line in finds.read_text(encoding="utf-8").splitlines():
        f = json.loads(line)
        n["finds"] += 1
        row = picture(f.get("row"))
        if row is None:
            n["no_picture"] += 1
            continue
        item = (read or name)(row)[0]
        if item is None or (items()[item]["kind"] == "Chest") != (f["kind"] == "chest"):
            n["no_name"] += 1  # the icon and the text must agree
            continue
        places.note(item, area, f["pos"], now=f["seen"])
        if f.get("pressed"):
            places.note(item, area, f["pos"], taken=True, now=f["pressed"])
        n["named"] += 1
    return n


def main() -> None:
    import cv2

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("read", "check", "fill"))
    ap.add_argument("folder", help="for fill: the finds file")
    ap.add_argument("--area")
    ap.add_argument("--runs", help="where the run folders are, if not beside the map")
    ap.add_argument("--truth")
    a = ap.parse_args()
    truth = json.loads(Path(a.truth).read_text(encoding="utf-8")) if a.truth else {}
    if a.what == "check" and not truth:
        ap.error("check needs --truth")
    if a.what == "fill":
        if not a.area:
            ap.error("fill needs --area")
        if not passed():
            raise SystemExit("first the check on real rows must pass, with this reader (NAMES_RULE.md)")  # fmt: skip
        print(json.dumps(fill(a.folder, a.area, Places(), runs=a.runs)))
        return
    pairs = []
    for f in sorted(Path(a.folder).glob("*.png")):
        if a.what == "check" and f.name not in truth:
            continue
        n, t = name(cv2.imread(str(f)))
        print(json.dumps({"file": f.name, "text": t, "item": n}))
        pairs.append((truth.get(f.name), n))
    if a.what == "check":
        s = score(pairs)
        s["enough"] = s["item_rows"] >= 50 and s["other_rows"] >= 30
        s["version"] = version()
        PRIVATE.mkdir(parents=True, exist_ok=True)
        (PRIVATE / "names_checked.json").write_text(json.dumps(s))
        print(json.dumps(s))


if __name__ == "__main__":
    main()
