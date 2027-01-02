"""Real player ratings for the Game Scout list, from Steam's public store pages (no key, read-only).

For each game not yet done (or all with --all): Steam store search -> exact-ish name match -> the store page's review
summary ("NN% of the N user reviews ... are positive"). Writes devtools/next_games/ratings.json with the date and the
source; games not on Steam are listed as such (their rating stays unknown, never guessed).
  python3 devtools/next_games/ratings.py [--all]
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = {
    "User-Agent": "Mozilla/5.0 (game-scout ratings)",
    "Cookie": "birthtime=0; lastagecheckage=1-January-1990; wants_mature_content=1",
}


def get(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower().split("(")[0])


# Our list's name -> the game's exact Steam name (only where they differ); None = the free version we mean is not on
# Steam (a Steam page of the same name is a different, paid product, so its rating would be the wrong game's).
ALIASES = {
    "Teeworlds / DDNet": "DDraceNetwork", "Brogue CE": "Brogue: Community Edition",
    "Cataclysm: DDA": "Cataclysm: Dark Days Ahead", "Grand Theft Auto V (Story Mode)": "Grand Theft Auto V Enhanced",
    "shapez (community edition)": None, "Dwarf Fortress Classic": None, "Simutrans": "Simutrans",
}  # fmt: skip
NOT_THE_GAME = ("soundtrack", "dlc", "pak64", "artbook", "demo", "playtest")


def steam_rating(title: str):
    term = ALIASES.get(title, title.split("(")[0].strip())
    if term is None:
        return {"on_steam": False, "note": "the free version we mean is not on Steam"}
    q = urllib.parse.quote(term)
    items = json.loads(
        get(f"https://store.steampowered.com/api/storesearch/?term={q}&cc=us&l=en")
    ).get("items", [])
    hit = next(
        (
            i
            for i in items
            if norm(i["name"]) == norm(term)
            and not any(w in i["name"].lower() for w in NOT_THE_GAME)
        ),
        None,
    )
    if not hit:
        return {"on_steam": False}
    page = get(f"https://store.steampowered.com/app/{hit['id']}/?l=english&cc=us")
    allt = re.search(
        r"(\d+)% of the ([\d,]+) user reviews for this game are positive", page
    )
    lang = re.search(
        r"(\d+)% of the ([\d,]+) user reviews in your language are positive", page
    )
    m, scope = (
        (allt, "all languages") if allt else (lang, "English") if lang else (None, None)
    )
    out = {"on_steam": True, "steam_name": hit["name"], "appid": hit["id"],
           "free": (hit.get("price") or {}).get("final", 0) == 0}  # fmt: skip
    if m:
        out.update(
            positive_pct=int(m.group(1)),
            reviews=int(m.group(2).replace(",", "")),
            scope=scope,
        )
    return out


def main() -> int:
    reg = json.loads((HERE / "registry.json").read_text(encoding="utf-8"))["games"]
    todo = (
        reg
        if "--all" in sys.argv
        else [
            g for g in reg if (g.get("development") or {}).get("stage") != "COMPLETED"
        ]
    )
    rows = []
    for g in todo:
        try:
            r = steam_rating(g["title"])
        except Exception as e:  # noqa: BLE001
            r = {"error": f"{type(e).__name__}: {e}"}
        rows.append({"game_id": g["game_id"], "title": g["title"], "looks": g.get("looks"), "platform": g.get("platform"),
                     "stage": (g.get("development") or {}).get("stage"), **r})  # fmt: skip
        time.sleep(1.0)  # be polite to the store
    out = {
        "source": "Steam store pages (public review summary)",
        "fetched": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()),
        "games": rows,
    }
    (HERE / "ratings.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n"
    )
    print(
        json.dumps(
            {
                "games": len(rows),
                "on_steam": sum(1 for r in rows if r.get("on_steam")),
                "rated": sum(1 for r in rows if "positive_pct" in r),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
