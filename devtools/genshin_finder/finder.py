"""Where do I get this item? And: is something I want close to where I am? For Genshin Impact; sends nothing to the game.

    python devtools/genshin_finder/finder.py find "cor lapis"
    python devtools/genshin_finder/finder.py list --region Liyue --way mine

Two kinds of knowledge, kept apart:
- items.json: what exists, how to get it, in which area, from which enemy or domain (public facts, see build.py). It has no exact spots.
- places.jsonl: the exact spots the explorer has seen itself. Private, only under .dev-data, never published.
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
import re
import time
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIVATE = HERE.parents[1] / ".dev-data" / "genshin-loot"
MAP = "https://act.hoyolab.com/ys/app/interactive-map/index.html"
HOW = {
    "pick": "walk up to it and press F",
    "mine": "break the rock (heavy weapon or Geo), then press F",
    "cut": "hit the tree, the wood goes into the bag",
    "catch": "small animal: walk slowly, press F when close",
    "fish": "at a fishing place, with rod and bait",
    "fight": "beat the enemy, then press F on what it drops",
    "boss": "beat the boss; the reward costs Resin",
    "domain": "clear the domain; the reward costs Resin",
    "open": "open the chest with F",
    "buy": "buy it",
    "make": "cook, craft or forge it",
    "reward": "a reward for exploring",
}
WALKING = (
    "pick",
    "mine",
    "cut",
    "catch",
    "open",
    "fight",
)  # what the explorer could take on its way
CHEST_DETOUR_PX, CHEST_HEALTH = 25.0, 0.6


@lru_cache(maxsize=1)
def items() -> dict:
    if not (HERE / "items.json").exists():
        raise FileNotFoundError(
            "the item list is not on this computer yet: run python devtools/genshin_finder/build.py once"
        )
    d = json.loads((HERE / "items.json").read_text(encoding="utf-8"))["items"]
    return {x["name"]: x for x in d}


def plain(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("-", " ")).strip()


def search(what: str, most: int = 5) -> list:
    """The best matches first: the same name, then names with these words, then similar spelling, then the kind or the enemy."""
    q = plain(what)
    if not q:
        return []
    q1 = q[:-1] if q.endswith("s") else q
    names = {plain(n): n for n in items()}
    if q in names:
        return [items()[names[q]]]
    hit = [
        n
        for p, n in sorted(names.items(), key=lambda a: len(a[0]))
        if q in p or q1 in p
    ]
    close = difflib.get_close_matches(q, list(names), most, 0.75)
    hit += [names[p] for p in close if names[p] not in hit]
    if not hit:
        hit = [n for n, x in items().items() if q1 in plain(" ".join([x["kind"], *x["enemies"], *x["domains"]]))]  # fmt: skip
    return [items()[n] for n in hit[:most]]


def back(h) -> str:
    return {0: "never: only once", None: "not known"}.get(
        h, f"about {h} hours after taking it"
    )


def answer(x: dict) -> dict:
    """One item in the shape a person or an AI helper can use at once."""
    out = {"name": x["name"], "kind": x["kind"], "how": [f"{w}: {HOW[w]}" for w in x["ways"]] or ["we don't know a way to get it"],
           "where": x["where"], "regions": x["regions"], "comes_back": back(x["back_after_h"]), "found_while_walking": x["outside"]}  # fmt: skip
    if x["enemies"]:
        out["enemies"] = x["enemies"][:12]
        if len(x["enemies"]) > 12:
            out["more_enemies"] = len(x["enemies"]) - 12
    for k in ("domains", "days"):
        if x[k]:
            out[k] = x[k]
    if set(x["ways"]) & {"boss", "domain"}:
        out["note"] = "The reward costs Resin: the AI must never spend it without the player's yes."  # fmt: skip
    return out


def find(what: str, most: int = 3) -> dict:
    hits = search(what, most)
    if not hits:
        return {"found": 0, "say": f"I don't know an item called {what!r}."}
    return {"found": len(hits), "items": [answer(x) for x in hits], "exact_spots": f"Our list has areas, no exact spots. All spots: the official map, {MAP}",
            "checked_in_the_game": False}  # fmt: skip


def listing(region: str = "", way: str = "", kind: str = "", most: int = 60) -> dict:
    if way and way not in HOW:
        return {"error": f"way must be one of {', '.join(HOW)}"}
    got = [
        x["name"]
        for x in items().values()
        if x["loot"]
        and (not region or plain(region) in map(plain, x["regions"]))
        and (not way or way in x["ways"])
        and (not kind or plain(kind) in plain(x["kind"]))
    ]
    return {"total": len(got), "names": got[:most]}


class Places:
    """The spots the explorer has seen: which item, where on its own map (minimap pixels), when seen, when taken."""

    def __init__(self, folder=PRIVATE):
        self.folder = Path(folder).resolve()
        if ".dev-data" not in self.folder.parts:
            raise ValueError("places are private: the folder must be under .dev-data")
        self.file = self.folder / "places.jsonl"
        self.all = [json.loads(s) for s in self.file.read_text(encoding="utf-8").splitlines()] if self.file.exists() else []  # fmt: skip

    def note(self, item: str, area: str, pos, taken: bool = False, now=None, near: float = 4.0) -> dict:  # fmt: skip
        """Remember a spot. The same item within ``near`` pixels is the same spot."""
        if item not in items():
            raise ValueError(f"not in the list: {item!r}")
        x, y = (float(v) for v in pos)
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError("a spot needs two numbers")
        now = time.time() if now is None else now
        for p in self.all:
            if (p["item"], p["area"]) == (item, area) and math.dist(p["pos"], (x, y)) <= near:  # fmt: skip
                break
        else:
            p = {"item": item, "area": area, "pos": [round(x, 1), round(y, 1)], "taken": None}  # fmt: skip
            self.all.append(p)
        p["seen"] = now
        if taken:
            p["taken"] = now
        self.folder.mkdir(parents=True, exist_ok=True)
        part = self.file.with_suffix(".part")
        part.write_text("".join(json.dumps(p) + "\n" for p in self.all), encoding="utf-8")  # fmt: skip
        part.replace(self.file)
        return p

    @staticmethod
    def there(p: dict, now: float):
        """Is it there now? True, False, or None: taken, and we don't know when it comes back."""
        if p["taken"] is None:
            return True
        h = items()[p["item"]]["back_after_h"]
        return False if h == 0 else None if h is None else now - p["taken"] >= h * 3600

    def near(self, area: str, pos, wants=(), far: float = 60.0, now=None) -> list:
        """What is close, nearest first. Without wishes: everything. A chest is always told: it is worth the way for everybody."""
        now = time.time() if now is None else now
        names = set()
        for w in wants:
            hits = search(w, 1)
            names |= {hits[0]["name"]} if hits else set()
        out = []
        for p in self.all:
            d = math.dist(p["pos"], pos)
            chest = items()[p["item"]]["kind"] == "Chest"
            if p["area"] == area and d <= far and self.there(p, now) and (not wants or chest or p["item"] in names):  # fmt: skip
                way = math.degrees(math.atan2(p["pos"][0] - pos[0], pos[1] - p["pos"][1])) % 360  # fmt: skip
                out.append({"item": p["item"], "pos": p["pos"], "away_px": round(d, 1), "way": round(way)})  # fmt: skip
        return sorted(out, key=lambda q: q["away_px"])


def chest_now(away_px: float, enemies, health, walking: bool, prompt=None) -> tuple:
    """May the explorer go to a chest it sees, and open it? (True or False, why). The owner wishes it (2026-12-27); everything unknown means no.

    ``enemies``: how many are in view, None when nobody looked. ``health``: 0..1 or None. ``prompt``: what the F panel stands for once it is
    close: "open", something else, or None while there is no panel. A guarded or locked chest shows no panel: then leave it.
    """
    if enemies is None or enemies > 0:
        return False, "enemies near" if enemies else "nobody looked for enemies"
    if health is None or health < CHEST_HEALTH:
        return False, "health too low or unknown"
    if not walking:
        return False, "not walking on solid ground"
    if prompt is None:
        return (True, "go there") if away_px <= CHEST_DETOUR_PX else (False, "too far for a detour")  # fmt: skip
    return (True, "press F once") if prompt == "open" else (False, "this F does something else")  # fmt: skip


def register(tool, obj) -> None:
    """The finder's tools for the project connector (devtools/claude_connector/server.py): register(tool, _obj)."""
    text, num = {"type": "string"}, {"type": "number"}

    @tool("loot_find", "Genshin Impact: how and where to get an item (area, enemy, domain, days, when it comes back). Sends nothing to the game.",
          obj({"item": text}, ["item"]))  # fmt: skip
    def _find(a):
        return find(str(a["item"]))

    @tool("loot_list", "Genshin Impact: items that can be looted, by region, way (pick, mine, cut, catch, fish, fight, boss, domain, open) or kind.",
          obj({"region": text, "way": text, "kind": text}))  # fmt: skip
    def _list(a):
        return listing(a.get("region", ""), a.get("way", ""), a.get("kind", ""))

    @tool("loot_near", "Spots our own explorer has seen near a position on its private map: wished items, and always chests. Taken things are left out until they are back.",
          obj({"area": text, "x": num, "y": num, "wants": {"type": "array", "items": text}}, ["area", "x", "y"]))  # fmt: skip
    def _near(a):
        return {"near": Places().near(a["area"], (a["x"], a["y"]), a.get("wants") or ())}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    f = sub.add_parser("find")
    f.add_argument("item")
    q = sub.add_parser("list")
    for k in ("region", "way", "kind"):
        q.add_argument("--" + k, default="")
    a = ap.parse_args()
    r = find(a.item) if a.what == "find" else listing(a.region, a.way, a.kind)
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
