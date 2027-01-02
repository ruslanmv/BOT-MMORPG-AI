"""Audit Game Scout screenshots: our own captures first, then the external research references.

For every game: which images exist, where they came from, whether they load, are real images,
their size, aspect ratio and checksum, duplicates, and whether they may be shown publicly.
External references stay internal-only (no redistribution rights established); only our own
captures are marked public_ok. Writes devtools/next_games/screenshots.json and prints coverage.

  python3 devtools/next_games/audit_screenshots.py [--offline]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
UA = {"User-Agent": "Mozilla/5.0 (game-scout screenshot audit)"}


def previews() -> dict:
    s = (HERE / "previews.js").read_text(encoding="utf-8")
    return json.loads(s.split("const previews = ")[1].strip().rstrip(";"))


def inspect_bytes(data: bytes) -> dict:
    from PIL import Image

    try:
        im = Image.open(io.BytesIO(data))
        w, h = im.size
        fmt = im.format
        im.verify()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "problem": f"not a readable image ({type(e).__name__})"}
    aspect = round(w / h, 3) if h else 0
    problems = []
    if w < 640 or h < 360:
        problems.append("below 640x360")
    if not 1.2 <= aspect <= 2.4:
        problems.append(f"unusual aspect {aspect}")
    return {"ok": True, "width": w, "height": h, "format": fmt, "aspect": aspect,
            "sha256": hashlib.sha256(data).hexdigest(), "problems": problems}  # fmt: skip


def fetch(url: str) -> bytes | None:
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=UA), timeout=30
        ) as r:
            return r.read(15_000_000)
    except Exception:  # noqa: BLE001
        return None


def own_captures() -> dict[str, list[dict]]:
    """Our own real captures already in the repo, keyed by plan title."""
    out: dict[str, list[dict]] = {}
    cat = json.loads((REPO / "docs" / "games" / "catalog.json").read_text(encoding="utf-8"))
    games = cat.get("games", cat) if isinstance(cat, dict) else cat
    import registry

    by_cat = {v: k for k, v in registry.CATALOG.items()}  # catalog id -> plan title
    for g in games:
        title = by_cat.get(g.get("id"), g.get("title", g.get("id")))
        for path in [g.get("cover")] + list(g.get("screenshots") or []):
            if not path:
                continue
            p = (
                REPO / "docs" / path
                if not str(path).startswith("docs/")
                else REPO / path
            )
            if p.exists():
                out.setdefault(title, []).append(
                    {
                        "path": str(p.relative_to(REPO)),
                        "source": "our own capture (Game Library)",
                        "kind": "own",
                    }
                )
    for p in sorted(REPO.glob("docs/*-results/**/gameplay/*.jpg")) + sorted(
        p
        for p in REPO.glob("devtools/next_games/media/*.jpg")
        if not p.stem.endswith("_card")
    ):
        title = p.stem.split("__")[0].replace("_", " ")
        out.setdefault(title, []).append(
            {
                "path": str(p.relative_to(REPO)),
                "source": "our own capture",
                "kind": "own",
            }
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--offline", action="store_true", help="skip fetching external references"
    )
    a = ap.parse_args()
    import plan_100

    titles = [r["title"] for r in plan_100.build()]
    prev = previews()
    own = own_captures()
    today = dt.date.today().isoformat()
    records, seen = {}, {}
    for t in titles:
        imgs = []
        for o in own.get(t, []):
            data = (REPO / o["path"]).read_bytes()
            info = inspect_bytes(data)
            imgs.append({**o, **info, "public_ok": info.get("ok", False), "licence": "ours (project)",
                         "acquired": today})  # fmt: skip
        ref = prev.get(t)
        if ref:
            rec = {"kind": "external_reference", "url": ref["image"], "source": ref["source"],
                   "publisher": re.sub(r"^www\.", "", ref["source"].split("/")[2]), "licence": "unknown (research only)",
                   "public_ok": False, "acquired": today}  # fmt: skip
            if not a.offline:
                data = fetch(ref["image"])
                rec.update(
                    inspect_bytes(data)
                    if data
                    else {"ok": False, "problem": "could not download"}
                )
            rec["match_review"] = "needs human check: does it show this game?"
            imgs.append(rec)
        for im in imgs:
            h = im.get("sha256")
            if h:
                if h in seen and seen[h] != t:
                    im.setdefault("problems", []).append(f"duplicate of {seen[h]}")
                seen.setdefault(h, t)
        records[t] = imgs

    def usable(im: dict) -> bool:
        return bool(im.get("ok")) and not any(
            "duplicate" in p for p in im.get("problems", [])
        )

    own_n = sum(
        1 for t in titles if any(i["kind"] == "own" and usable(i) for i in records[t])
    )
    any_n = sum(1 for t in titles if any(usable(i) for i in records[t]))
    report = {"schema": "scout-screenshots.v1", "audited": today, "games": len(titles),
              "coverage_own_public": f"{own_n}/{len(titles)}", "coverage_any_working": f"{any_n}/{len(titles)}"
              if not a.offline else "not checked (offline)",
              "missing": [t for t in titles if not any(usable(i) for i in records[t])], "images": records}  # fmt: skip
    (HERE / "screenshots.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False) + "\n"
    )
    print(
        json.dumps(
            {k: report[k] for k in ("coverage_own_public", "coverage_any_working")}
        ),
        "missing:",
        len(report["missing"]),
    )


if __name__ == "__main__":
    main()
