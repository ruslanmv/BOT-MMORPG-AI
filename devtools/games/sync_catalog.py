"""Fill docs/games/catalog.json's `tutorial` blocks from the published tutorials (dev tool).

For every game in the catalog, read
``bot-mmorpg-ai-videos/tutorials/<repo-name>/tutorial.json`` (``library-tutorial.v1``, written by
AI Video Studio's ``tools/publish_to_library.py`` after the owner approved the video), check that
every file it lists is on the Hub, read the video durations, and copy what the store page shows
(title, videos, captions, thumbnail, chapters, credit) into the catalog. A game without a published
tutorial gets ``"tutorial": null`` and its page shows only the other media. Nothing is uploaded.

    python3 devtools/games/sync_catalog.py            # writes docs/games/catalog.json
    python3 devtools/games/sync_catalog.py --check    # exit 1 if the file would change
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "docs" / "games" / "catalog.json"
BASE = "https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-videos/resolve/main/"


def mmss(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def _get_json(url: str) -> Optional[dict]:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def _exists(url: str) -> bool:
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except urllib.error.HTTPError:
        return False


def _duration(url: str) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", url],
        capture_output=True, text=True, timeout=120, check=True,
    )  # fmt: skip
    return float(r.stdout.strip())


def tutorial_block(tj: Optional[dict], exists: Callable[[str], bool],
                   duration: Callable[[str], float]) -> Optional[dict]:  # fmt: skip
    """The store page's tutorial block from a library-tutorial.v1 file (pure, tested)."""
    if tj is None:
        return None
    if tj.get("schema") != "library-tutorial.v1":
        raise SystemExit(f"unexpected tutorial schema {tj.get('schema')!r}")
    videos = tj.get("videos") or []
    wide = next((v for v in videos if v["path"].endswith("16x9.mp4")), None)
    tall = next((v for v in videos if v["path"].endswith("9x16.mp4")), None)
    if wide is None:
        raise SystemExit("tutorial.json lists no 16:9 video")
    if (wide.get("approval") or {}).get("decision", "").startswith(
        "owner_approved"
    ) is False:
        raise SystemExit("the 16:9 tutorial is not owner-approved")
    vtt = tj["captions"]["path"].rsplit(".", 1)[0] + ".vtt"
    files = [wide["path"], tj["thumbnail"], tj["captions"]["path"], vtt] + (
        [tall["path"]] if tall else []
    )
    missing = [f for f in files if not exists(BASE + f)]
    if missing:
        raise SystemExit(f"listed in tutorial.json but not on the Hub: {missing}")
    block = {
        "title": wide["title"],
        "video": wide["path"],
        "video_sha256": wide["sha256"],
        "duration": mmss(duration(BASE + wide["path"])),
        "thumbnail": tj["thumbnail"],
        "captions_vtt": vtt,
        "chapters": [[c["t"], c["title"]] for c in (wide.get("chapters") or [])],
        "short": tall["path"] if tall else None,
        "short_duration": mmss(duration(BASE + tall["path"])) if tall else None,
        "made_with": tj.get("made_with", ""),
        "disclosure": tj.get("disclosure", ""),
    }
    return block


def sync(catalog: dict, get_json=_get_json, exists=_exists, duration=_duration) -> dict:
    out = json.loads(json.dumps(catalog))
    for g in out["games"]:
        name = g["repo"].split("/")[-1]
        g["tutorial"] = tutorial_block(
            get_json(f"{BASE}tutorials/{name}/tutorial.json"), exists, duration
        )
        for m in g["media"]:
            if m.get("src") and not m.get("local") and not exists(BASE + m["src"]):
                raise SystemExit(f"{g['id']}: media not on the Hub: {m['src']}")
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    before = CATALOG.read_text(encoding="utf-8")
    after = json.dumps(sync(json.loads(before)), indent=2, ensure_ascii=False) + "\n"
    if a.check:
        print("up to date" if after == before else "catalog.json is out of date")
        return 0 if after == before else 1
    CATALOG.write_text(after, encoding="utf-8")
    for g in json.loads(after)["games"]:
        t = g["tutorial"]
        print(
            g["id"],
            "tutorial:",
            f"{t['title']} ({t['duration']})" if t else "none published yet",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
