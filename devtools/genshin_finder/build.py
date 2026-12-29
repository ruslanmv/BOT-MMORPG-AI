"""Make items.json: everything in Genshin Impact that can be looted, how, where, and when it comes back.

    python -I devtools/genshin_finder/build.py --folder <empty folder>   # downloads the fixed version named below, or uses the files already there

Facts only, no pictures, no descriptions, no map coordinates. Item names, "where to get it", enemies' and domains' rewards: genshin-db by theBowja
(MIT licence). Chests and the time until something comes back: Genshin Impact Wiki, pages Chest and Reset (CC BY-SA). We did not check them in the game.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import urllib.request
from pathlib import Path

COMMIT = "005ae9d5174620f2dc82da2aeed4a5d3fce64ef1"
URL = f"https://raw.githubusercontent.com/theBowja/genshin-db-dist/{COMMIT}/data/gzips/english-%s.min.json.gzip"
WIKI = ["Chest, revision 2219297 (2026-12-09)", "Reset, revision 2171928 (2026-09-10)"]
PARTS = ("materials", "enemies", "domains", "animals", "geographies")
REGIONS = ("Mondstadt", "Liyue", "Inazuma", "Sumeru", "Fontaine", "Natlan", "Nod-Krai", "Snezhnaya")  # fmt: skip
OUTSIDE = (
    "pick",
    "mine",
    "cut",
    "catch",
    "fish",
    "fight",
    "boss",
    "open",
)  # met while walking about
MINED = {"Forging Ore"}
MINED_NAMES = {"Cor Lapis", "Noctilucous Jade", "Clearwater Jade", "Crystal Marrow", "Electro Crystal"}  # fmt: skip
CAUGHT = {"Butterfly Wings", "Crystal Core", "Lizard Tail", "Luminescent Spine", "Frog", "Loach Pearl", "Crab", "Eel Meat",
          "Etherwing Moth", "Onikabuto", "Scarab", "Fish"}  # fmt: skip
NOT_LOOT = ("Realm Depot", "Serenitea", "Gift Shop", "Convert Wood", "Souvenir")
HOURS = {"White Iron Chunk": 48, "Starsilver": 48, "Electro Crystal": 48, "Flaming Flower Stamen": 48, "Mist Flower Corolla": 48,
         "Crystal Chunk": 72, "Amethyst Lump": 72, "Iron Chunk": 24}  # fmt: skip
CHESTS = {
    "Common Chest": "Nearly everywhere. Some are guarded: beat the enemies first.",
    "Exquisite Chest": "Mostly locked until the enemies nearby are beaten or a puzzle is solved.",
    "Precious Chest": "Well hidden places. May be locked until enemies are beaten or a puzzle is solved.",
    "Luxurious Chest": "Very well hidden places, after some puzzles, and in Shrines of Depths (needs a key).",
    "Remarkable Chest": "Tsurumi Island, Sumeru, Fontaine, Chenyu Vale, Natlan, Nod-Krai, Snezhnaya. Gives furniture plans.",
}


def load(folder: Path) -> dict:
    out = {}
    for part in PARTS:
        f = folder / f"english-{part}.gz"
        if not f.exists():
            urllib.request.urlretrieve(URL % part, f)  # noqa: S310
        d = json.loads(gzip.open(f).read())["data"]
        d = d.get("English", d)
        out[part] = list(d.get(part, d).values())
    return out


def ways_of(name: str, kind: str, category: str, text: str, dropped: bool, boss: bool, domain: bool) -> list:  # fmt: skip
    ways = []
    low = text.lower()
    if kind == "Fish" or "from fishing" in low:
        ways.append("fish")
    elif category == "WOOD":
        ways.append("cut")
    elif name in CAUGHT or "by catching" in low or "by hunting" in low:
        ways.append("catch")
    elif kind in MINED or name in MINED_NAMES:
        ways.append("mine")
    elif (
        re.search(r"\b(found|gathered) ", low)
        or name.endswith("oculus")
        or name == "Crimson Agate"
    ):
        ways.append("pick")
    if dropped or ("dropped" in low and not boss):
        ways.append("fight")
    if boss or "challenge rew" in low:
        ways.append("boss")
    if domain:
        ways.append("domain")
    for word, way in (("sold", "buy"), ("purchase", "buy"), ("stardust exchange", "buy"), ("processed", "make"), ("craft", "make"),
                      ("forged", "make"), ("exploration reward", "reward"), ("rank reward", "reward"), ("event reward", "reward")):  # fmt: skip
        if word in low and way not in ways:
            ways.append(way)
    return ways


def back_after(name: str, kind: str, ways: list):
    """Hours until it is there again; 0: never; None: we don't know."""
    if name in HOURS:
        return HOURS[name]
    if name.endswith("oculus") or name == "Crimson Agate" or "open" in ways:
        return 0
    if kind.startswith("Local Specialty"):
        return 48
    if "fish" in ways:
        return 72
    if "catch" in ways:
        return 12
    if kind == "Cooking Ingredient" and "pick" in ways:
        return 24
    return 12 if ways[:1] == ["fight"] else None


def build(d: dict) -> list:
    drops, bosses, rooms = {}, {}, {}
    for e in d["enemies"]:
        for r in e.get("rewardPreview") or []:
            to = bosses if e.get("enemyType") == "BOSS" else drops
            to.setdefault(r["name"], set()).add(e["name"])
    for q in d["domains"]:
        for r in q.get("rewardPreview") or []:
            rooms.setdefault(r["name"], {})[q["entranceName"]] = q.get("regionName")
    region_of = {g["areaName"]: g["regionName"] for g in d["geographies"] if g.get("areaName") and g.get("regionName")}  # fmt: skip
    region_of |= {r: r for r in REGIONS}
    items: dict = {}
    for m in d["materials"]:
        name, kind = m["name"], m.get("typeText") or "Other"
        if "(Display)" in name or m.get("category") == "ITEM_VIRTUAL":
            continue
        where = [
            re.sub(r"^Recommendation: ", "", s)
            for s in m.get("sources") or []
            if not s.startswith(("Placeholder", "Go to collect", "Check the Enemies")) and not any(n in s for n in NOT_LOOT)
        ]  # fmt: skip
        text = " | ".join(where)
        room = dict(rooms.get(name, {}))
        ways = ways_of(name, kind, m.get("category", ""), text, name in drops, name in bosses, bool(room))  # fmt: skip
        regions = {r for a, r in region_of.items() if r in REGIONS and re.search(rf"\b{re.escape(a)}", kind + " | " + text)}  # fmt: skip
        regions |= {r for r in room.values() if r in REGIONS}
        x = items.setdefault(name, {"name": name, "kind": kind, "ways": [], "where": [], "regions": [], "enemies": [], "domains": []})  # fmt: skip
        for k, v in (("ways", ways), ("where", where), ("regions", sorted(regions)), ("domains", sorted(room)),
                     ("enemies", sorted(drops.get(name, set()) | bosses.get(name, set())))):  # fmt: skip
            x[k] += [i for i in v if i not in x[k]]
        x["days"] = m.get("daysOfWeek") or []
        x["back_after_h"] = back_after(name, kind, x["ways"])
    for name, where in CHESTS.items():
        items[name] = {"name": name, "kind": "Chest", "ways": ["open"], "where": [where], "regions": [], "enemies": [], "domains": [],
                       "days": [], "back_after_h": 0}  # fmt: skip
    sets = {n for n in rooms if n not in items and n not in ("Mora", "Adventure EXP", "Companionship EXP")}  # fmt: skip
    for name in sorted(sets):
        got = rooms[name]
        items[name] = {"name": name, "kind": "Artifact set", "ways": ["domain"] + (["boss"] if name in bosses else []), "where": [],
                       "regions": sorted({r for r in got.values() if r in REGIONS}), "enemies": sorted(bosses.get(name, set())),
                       "domains": sorted(got), "days": [], "back_after_h": None}  # fmt: skip
    for x in items.values():
        x["outside"] = any(w in OUTSIDE for w in x["ways"])
        x["loot"] = x["outside"] or "domain" in x["ways"]
    return sorted(items.values(), key=lambda x: x["name"].lower())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--folder", required=True, help="where the downloads are or go")
    a = ap.parse_args()
    Path(a.folder).mkdir(parents=True, exist_ok=True)
    items = build(load(Path(a.folder)))
    out = Path(__file__).with_name("items.json")
    head = {"sources": {"genshin-db (MIT, theBowja)": COMMIT, "Genshin Impact Wiki (CC BY-SA)": WIKI}, "checked_in_the_game": False}  # fmt: skip
    lines = ",\n".join(json.dumps(x, ensure_ascii=False) for x in items)
    out.write_text(json.dumps(head)[:-1] + ',\n"items": [\n' + lines + "\n]}\n", encoding="utf-8")  # fmt: skip
    count: dict = {}
    for x in items:
        for w in x["ways"] or ["unknown"]:
            count[w] = count.get(w, 0) + 1
    print(json.dumps({"items": len(items), "loot": sum(x["loot"] for x in items), "outside": sum(x["outside"] for x in items), "ways": count}))  # fmt: skip


if __name__ == "__main__":
    main()
