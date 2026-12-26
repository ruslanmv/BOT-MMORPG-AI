"""The 100-game plan: data + a local HTML page (dev only, not part of the public website).

  python3 devtools/next_games/plan_100.py      -> devtools/next_games/plan_100.json + plan.html + scout.html

Priority rule (owner, 2026-12-20): games that run in the Claude sandbox (Linux, CPU, 4 cores) first,
then the best-looking, most viral free games, bots allowed (built for bots, own/private servers or
offline). Windows PC games are fine when needed (docs/windows-pc-sessions.md).
"looks"/"viral" are editorial 1-5 estimates, not measurements. Status values come from our own
records: passed/failed/design/paused/blocked = tested here (docs/*-task.md); "runs here" = verified
running in the sandbox, no bot yet; "planned" = researched only, not verified.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

# title, genre, where, how our AI connects, looks, viral, status, licence, note
G = [
    # --- already tested here ---
    (
        "SuperTuxKart",
        "racing",
        "sandbox",
        "pystk2 / app capture",
        4,
        4,
        "passed",
        "open",
        "kart-close model public + tutorial",
    ),
    (
        "FlightGear",
        "flying",
        "sandbox",
        "property server / app capture",
        4,
        4,
        "passed",
        "open",
        "banking model public + tutorial",
    ),
    (
        "StarCraft II",
        "strategy",
        "sandbox",
        "Blizzard AI API (python-sc2)",
        5,
        5,
        "passed",
        "f2p",
        "48/48 vs Medium+Hard; round 2 failed; real footage needs the PC",
    ),
    (
        "0 A.D.",
        "strategy",
        "sandbox",
        "RL interface",
        5,
        4,
        "passed",
        "open",
        "narrow pass; stronger player next",
    ),
    (
        "Screeps",
        "MMO coding",
        "sandbox",
        "official server + API",
        3,
        3,
        "passed",
        "free server",
        "official world costs money",
    ),
    (
        "Battlesnake",
        "arena",
        "sandbox",
        "official API",
        3,
        3,
        "passed",
        "free",
        "online on a free HF Space",
    ),
    (
        "Robocode Tank Royale",
        "arena",
        "sandbox",
        "official bot API",
        3,
        3,
        "passed",
        "open",
        "",
    ),
    ("Lux AI S3", "strategy", "sandbox", "Kaggle env", 4, 3, "passed", "open", ""),
    ("Lux AI 2021", "strategy", "sandbox", "Kaggle env", 3, 2, "passed", "open", ""),
    ("Neural MMO", "MMO", "sandbox", "official env", 3, 3, "passed", "open", ""),
    ("OpenTTD", "tycoon", "sandbox", "Game Script AI", 3, 2, "passed", "open", ""),
    (
        "Battle for Wesnoth",
        "strategy",
        "sandbox",
        "Lua AI",
        4,
        3,
        "passed",
        "open",
        "narrow pass",
    ),
    (
        "ConnectX",
        "board",
        "sandbox",
        "Kaggle env",
        2,
        2,
        "passed",
        "open",
        "test world",
    ),
    (
        "Hungry Geese",
        "arena",
        "sandbox",
        "Kaggle env",
        2,
        2,
        "passed",
        "open",
        "test world",
    ),
    (
        "Planet Wars",
        "strategy",
        "sandbox",
        "Kaggle env",
        2,
        2,
        "passed",
        "open",
        "test world",
    ),
    (
        "Rock Paper Scissors",
        "board",
        "sandbox",
        "Kaggle env",
        1,
        1,
        "passed",
        "open",
        "test world",
    ),
    (
        "Xonotic",
        "arena shooter",
        "sandbox",
        "server QuakeC (our havocbot)",
        4,
        4,
        "design",
        "open",
        "+10-15% kills, not yet 70% wins",
    ),
    (
        "Battlecode",
        "strategy",
        "sandbox",
        "official engine",
        3,
        3,
        "design",
        "open",
        "",
    ),
    ("Kore Fleets", "strategy", "sandbox", "Kaggle env", 2, 2, "paused", "open", ""),
    ("Warzone 2100", "strategy", "sandbox", "JS AI", 4, 3, "failed", "open", ""),
    ("Hedgewars", "artillery", "sandbox", "engine + Lua", 4, 4, "failed", "open", ""),
    (
        "Mindustry",
        "factory/tower",
        "sandbox",
        "server JS console",
        4,
        4,
        "passed",
        "open",
        "",
    ),
    (
        "Endless Sky",
        "space",
        "sandbox",
        "screen model only",
        4,
        3,
        "blocked",
        "open",
        "no official bot input",
    ),
    (
        "Veloren",
        "RPG/MMO",
        "sandbox",
        "Rust client (to build)",
        5,
        4,
        "runs here",
        "open",
        "server runs headless",
    ),
    (
        "Luanti (Minetest)",
        "voxel",
        "sandbox",
        "Lua mods / app capture",
        4,
        4,
        "passed",
        "open",
        "look model; VoxeLibre next",
    ),
    (
        "Widelands",
        "strategy",
        "sandbox",
        "app capture",
        4,
        3,
        "passed",
        "open",
        "screen model",
    ),
    (
        "MetaDrive",
        "driving",
        "sandbox",
        "gym env",
        3,
        3,
        "passed",
        "open",
        "test world",
    ),
    (
        "CarRacing",
        "driving",
        "sandbox",
        "gym env",
        2,
        2,
        "passed",
        "open",
        "test world",
    ),
    (
        "highway-env",
        "driving",
        "sandbox",
        "gym env",
        2,
        2,
        "passed",
        "open",
        "test world",
    ),
    ("Crafter", "survival", "sandbox", "gym env", 2, 2, "passed", "open", "test world"),
    (
        "ViZDoom (Freedoom)",
        "shooter",
        "sandbox",
        "official API",
        3,
        3,
        "passed",
        "open",
        "test world",
    ),
    ("NetHack", "roguelike", "sandbox", "NLE", 1, 2, "passed", "open", "test world"),
    (
        "Miniworld",
        "3D maze",
        "sandbox",
        "gym env",
        1,
        1,
        "passed",
        "open",
        "test world",
    ),
    (
        "Knights Archers Zombies",
        "arcade",
        "sandbox",
        "PettingZoo",
        2,
        2,
        "passed",
        "open",
        "test world",
    ),
    (
        "LunarLander",
        "flying",
        "sandbox",
        "gym env",
        1,
        2,
        "failed",
        "open",
        "control failed; screen model ok",
    ),
    ("Flare", "RPG", "sandbox", "app capture", 3, 2, "passed", "open", "test world"),
    (
        "SuperTux",
        "platformer",
        "sandbox",
        "app capture",
        3,
        3,
        "passed",
        "open",
        "test world",
    ),
    # --- next in the sandbox (verify first) ---
    (
        "Beyond All Reason",
        "strategy",
        "sandbox",
        "Recoil engine AI (headless)",
        5,
        5,
        "runs here",
        "open",
        "runs headless in the AI Video Studio sandbox (2026-12-26); Tank Commander bot passed 13/20 vs BARb medium",
    ),
    (
        "Zero-K",
        "strategy",
        "sandbox",
        "Recoil engine AI",
        4,
        4,
        "blocked",
        "open",
        "same engine as BAR",
    ),
    (
        "Google Research Football",
        "football",
        "sandbox",
        "official env (Kaggle)",
        4,
        5,
        "planned",
        "open",
        "3D football; 'AI learns football'",
    ),
    (
        "MuJoCo humanoid (Gymnasium)",
        "physics",
        "sandbox",
        "gym env",
        3,
        5,
        "planned",
        "open",
        "'AI learns to walk' videos go viral",
    ),
    (
        "Unity ML-Agents examples",
        "physics",
        "sandbox",
        "official env (Linux build)",
        4,
        4,
        "planned",
        "open",
        "Soccer Twos, Walker",
    ),
    (
        "Pokemon Showdown (own server)",
        "battle sim",
        "sandbox",
        "official sim + bot protocol",
        4,
        5,
        "planned",
        "MIT sim + franchise IP",
        "local server; Pokémon is Nintendo IP: check before any video",
    ),
    (
        "Red Eclipse 2",
        "arena shooter",
        "sandbox",
        "built-in bots / server",
        4,
        4,
        "planned",
        "open",
        "",
    ),
    (
        "Stunt Rally 3",
        "racing",
        "sandbox",
        "app capture",
        5,
        4,
        "planned",
        "open",
        "beautiful; needs Xvfb GPU-less check",
    ),
    (
        "Speed Dreams",
        "racing",
        "sandbox",
        "robot API (C++)",
        4,
        3,
        "planned",
        "open",
        "",
    ),
    (
        "TORCS",
        "racing",
        "sandbox",
        "robot API / SCR server",
        3,
        3,
        "planned",
        "open",
        "",
    ),
    (
        "Rigs of Rods",
        "vehicle sim",
        "sandbox",
        "app capture / scripting",
        4,
        4,
        "planned",
        "open",
        "",
    ),
    (
        "OpenRA",
        "strategy",
        "sandbox",
        "AI bots (C#)",
        4,
        4,
        "planned",
        "open",
        "classic C&C remakes (free assets)",
    ),
    (
        "Unciv",
        "strategy",
        "sandbox",
        "AI / automation",
        3,
        3,
        "planned",
        "open",
        "Civ V-like",
    ),
    ("Freeciv", "strategy", "sandbox", "AI + server", 3, 3, "planned", "open", ""),
    (
        "Generals.io (bot server)",
        "strategy",
        "sandbox",
        "official bot API",
        3,
        4,
        "planned",
        "free",
        "online bots allowed; owner OK for entries",
    ),
    (
        "Lichess bot",
        "chess",
        "sandbox",
        "official bot API",
        3,
        4,
        "planned",
        "free",
        "lichess.org blocked from this sandbox",
    ),
    ("OGS Go bot", "go", "sandbox", "official bot API", 2, 3, "planned", "free", ""),
    (
        "CodinGame arenas",
        "coding",
        "sandbox",
        "official arenas",
        3,
        3,
        "planned",
        "free",
        "online, bots are the point",
    ),
    (
        "Pioneer Space Sim",
        "space",
        "sandbox",
        "Lua / app capture",
        5,
        4,
        "planned",
        "open",
        "",
    ),
    ("Naev", "space", "sandbox", "Lua AI", 4, 3, "planned", "open", ""),
    ("Oolite", "space", "sandbox", "JS scripting", 3, 3, "planned", "open", ""),
    ("Vega Strike", "space", "sandbox", "Python AI", 3, 3, "planned", "open", ""),
    (
        "PyFlyt drones",
        "flying",
        "sandbox",
        "gym env",
        3,
        4,
        "planned",
        "open",
        "earlier try not finished",
    ),
    (
        "gym-pybullet-drones",
        "flying",
        "sandbox",
        "gym env",
        3,
        4,
        "planned",
        "open",
        "",
    ),
    (
        "Armagetron Advanced",
        "arena",
        "sandbox",
        "built-in AI / server",
        3,
        3,
        "planned",
        "open",
        "light cycles",
    ),
    (
        "OpenArena",
        "arena shooter",
        "sandbox",
        "bot AI / server",
        3,
        3,
        "planned",
        "open",
        "",
    ),
    (
        "Unvanquished",
        "shooter/RTS",
        "sandbox",
        "bots / server",
        4,
        3,
        "planned",
        "open",
        "",
    ),
    ("AssaultCube", "shooter", "sandbox", "bots / server", 3, 3, "planned", "open", ""),
    (
        "Cube 2 Sauerbraten",
        "arena shooter",
        "sandbox",
        "bots / server",
        3,
        3,
        "planned",
        "open",
        "",
    ),
    (
        "Teeworlds / DDNet",
        "arena 2D",
        "sandbox",
        "own server",
        3,
        3,
        "planned",
        "open",
        "",
    ),
    ("Hypersomnia", "shooter 2D", "sandbox", "own server", 4, 3, "planned", "open", ""),
    ("OpenClonk", "action", "sandbox", "C4Script AI", 3, 3, "planned", "open", ""),
    (
        "Techmino",
        "puzzle",
        "sandbox",
        "app capture",
        4,
        4,
        "planned",
        "open",
        "Tetris-like; never on online ladders",
    ),
    (
        "shapez (community edition)",
        "factory",
        "sandbox",
        "app capture / mods",
        4,
        3,
        "planned",
        "open",
        "",
    ),
    (
        "Dwarf Fortress Classic",
        "simulation",
        "sandbox",
        "DFHack scripting",
        2,
        4,
        "planned",
        "free",
        "",
    ),
    (
        "Dungeon Crawl Stone Soup",
        "roguelike",
        "sandbox",
        "own server / API",
        2,
        3,
        "planned",
        "open",
        "",
    ),
    ("Brogue CE", "roguelike", "sandbox", "app capture", 3, 2, "planned", "open", ""),
    (
        "Cataclysm: DDA",
        "survival",
        "sandbox",
        "app capture",
        3,
        3,
        "planned",
        "open",
        "",
    ),
    (
        "Shattered Pixel Dungeon",
        "roguelike",
        "sandbox",
        "app capture",
        4,
        3,
        "planned",
        "open",
        "",
    ),
    ("Frogatto", "platformer", "sandbox", "app capture", 4, 3, "planned", "open", ""),
    (
        "Extreme Tux Racer",
        "racing",
        "sandbox",
        "app capture",
        3,
        2,
        "planned",
        "open",
        "",
    ),
    ("MegaGlest", "strategy", "sandbox", "AI scripting", 3, 2, "planned", "open", ""),
    ("Simutrans", "tycoon", "sandbox", "AI scripting", 2, 2, "planned", "open", ""),
    ("FreeCol", "strategy", "sandbox", "AI / server", 2, 2, "planned", "open", ""),
    (
        "Godot RL Agents examples",
        "mixed",
        "sandbox",
        "official env",
        3,
        3,
        "planned",
        "open",
        "",
    ),
    ("Yorg", "racing", "sandbox", "app capture", 3, 2, "planned", "open", ""),
    # --- Windows PC (owner's machine) ---
    (
        "Rocket League",
        "car football",
        "windows",
        "RLBot (offline)",
        5,
        5,
        "planned",
        "f2p",
        "starter bot in devtools/rlbot",
    ),
    (
        "Dota 2",
        "MOBA",
        "windows",
        "Lua bot scripting (local lobby)",
        5,
        5,
        "planned",
        "f2p",
        "scripts in devtools/dota2",
    ),
    (
        "StarCraft II real footage",
        "strategy",
        "windows",
        "replays in the game client",
        5,
        5,
        "planned",
        "f2p",
        "record our passed bot's replays",
    ),
    (
        "Beyond All Reason (graphics)",
        "strategy",
        "windows",
        "Recoil engine AI",
        5,
        5,
        "planned",
        "open",
        "AI army battles with full graphics",
    ),
    (
        "Trackmania Nations Forever",
        "racing",
        "windows",
        "TMInterface (offline)",
        4,
        5,
        "planned",
        "free",
        "offline only",
    ),
    (
        "Team Fortress 2 (own server)",
        "shooter",
        "windows",
        "server plugin bots",
        4,
        4,
        "planned",
        "f2p",
        "dedicated server could also run on Linux (disk!)",
    ),
    (
        "Counter-Strike 2 (offline vs bots)",
        "shooter",
        "windows",
        "observe / offline only",
        5,
        5,
        "planned",
        "f2p",
        "never on VAC servers; owner decision",
    ),
    (
        "CARLA",
        "driving",
        "windows",
        "official Python API",
        5,
        4,
        "planned",
        "open",
        "needs a GPU",
    ),
    (
        "Colosseum (AirSim)",
        "drone/driving",
        "windows",
        "official API",
        5,
        4,
        "planned",
        "open",
        "needs a GPU",
    ),
    (
        "Grand Theft Auto V (Story Mode)",
        "open world",
        "windows",
        "observe only (app capture)",
        5,
        5,
        "planned",
        "commercial",
        "never input, never GTA Online; models stay local",
    ),
    (
        "Genshin Impact",
        "open world RPG",
        "windows",
        "observe only (app capture)",
        5,
        5,
        "planned",
        "commercial",
        "terms forbid automation: record/describe only",
    ),
    (
        "War Thunder (replays only)",
        "vehicles",
        "windows",
        "observe only",
        5,
        4,
        "planned",
        "f2p",
        "replays/screens only",
    ),
    (
        "World of Tanks (replays only)",
        "vehicles",
        "windows",
        "observe only",
        4,
        4,
        "planned",
        "f2p",
        "replays/screens only",
    ),
    (
        "Apex Legends (watch only)",
        "shooter",
        "windows",
        "observe only",
        5,
        5,
        "planned",
        "f2p",
        "never input; screen-describing model only",
    ),
    (
        "Fortnite (watch only)",
        "shooter",
        "windows",
        "observe only",
        5,
        5,
        "planned",
        "f2p",
        "never input; screen-describing model only",
    ),
    (
        "Path of Exile (watch only)",
        "ARPG",
        "windows",
        "observe only",
        4,
        4,
        "planned",
        "f2p",
        "never input",
    ),
    (
        "Warframe (watch only)",
        "action",
        "windows",
        "observe only",
        5,
        4,
        "planned",
        "f2p",
        "never input",
    ),
]

STATUS_ORDER = {
    "passed": 0,
    "design": 1,
    "runs here": 2,
    "paused": 3,
    "planned": 4,
    "blocked": 5,
    "failed": 6,
}
WHERE_ORDER = {"sandbox": 0, "windows": 1}


def priority(row) -> float:
    title, genre, where, route, looks, viral, status, lic, note = row
    score = looks * 2 + viral * 2
    score += 6 if where == "sandbox" else 0  # sandbox first (owner rule)
    score += {
        "design": 4,
        "runs here": 4,
        "planned": 2,
        "blocked": 1,
        "paused": 0,
        "failed": -4,
        "passed": -6,
    }[status]
    score -= 6 if "observe only" in route or "watch only" in title else 0
    return score


def build() -> list[dict]:
    rows = []
    for r in G:
        title, genre, where, route, looks, viral, status, lic, note = r
        rows.append({"title": title, "genre": genre, "where": where, "route": route, "looks": looks,
                     "viral": viral, "status": status, "licence": lic, "note": note, "score": priority(r)})  # fmt: skip
    todo = sorted(
        [x for x in rows if x["status"] != "passed"], key=lambda x: -x["score"]
    )
    for i, x in enumerate(todo, 1):
        x["priority"] = i
    for x in rows:
        x.setdefault("priority", None)
    return rows


CSS = """body{font:15px system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:24px}
h1{margin:0 0 4px}p.sub{color:#9aa4b2;margin:0 0 16px}table{border-collapse:collapse;width:100%}
th,td{padding:6px 8px;border-bottom:1px solid #222a35;text-align:left;vertical-align:top}
th{position:sticky;top:0;background:#161b22;cursor:pointer}tr:hover td{background:#161b22}
.b{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600}
.passed{background:#1f6f3f}.design,.runs{background:#7a5b00}.planned{background:#2b3a55}.failed{background:#7a1f1f}
.blocked,.paused{background:#4a4a4a}.sandbox{background:#0b5d7a}.windows{background:#5a3d8a}
.bar{margin:0 0 12px}input,select{background:#161b22;color:#e6edf3;border:1px solid #30363d;padding:5px;border-radius:6px}
.cards{display:flex;gap:12px;margin:0 0 16px;flex-wrap:wrap}.card{background:#161b22;border-radius:10px;padding:10px 14px}
.card b{font-size:22px;display:block}"""


def page(rows: list[dict]) -> str:
    n = lambda f: sum(1 for x in rows if f(x))  # noqa: E731
    cards = [("games", len(rows)), ("passed", n(lambda x: x["status"] == "passed")),
             ("in work", n(lambda x: x["status"] in ("design", "runs here"))),
             ("run in sandbox", n(lambda x: x["where"] == "sandbox")), ("need Windows PC", n(lambda x: x["where"] == "windows"))]  # fmt: skip
    order = sorted(
        rows, key=lambda x: (x["priority"] is None, x["priority"] or 0, x["title"])
    )
    tr = []
    for x in order:
        st = x["status"].split()[0]
        tr.append(
            f"<tr data-where='{x['where']}' data-status='{x['status']}'><td>{x['priority'] or '✓'}</td>"
            f"<td><b>{html.escape(x['title'])}</b><br><small>{html.escape(x['genre'])}</small></td>"
            f"<td><span class='b {x['where']}'>{x['where']}</span></td><td>{html.escape(x['route'])}</td>"
            f"<td>{'★' * x['looks']}</td><td>{'🔥' * x['viral']}</td>"
            f"<td><span class='b {st}'>{x['status']}</span></td><td>{x['licence']}</td><td><small>{html.escape(x['note'])}</small></td></tr>"
        )
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>BOT-MMORPG-AI: 100-game plan (dev)</title>
<meta name="robots" content="noindex"><style>{CSS}</style></head><body>
<h1>100-game plan</h1>
<a style="color:#67e1d0" href="scout.html">Open Game Scout →</a>
<p class="sub">Dev only (not on the public site). Priority: runs in the Claude sandbox first, then best-looking and most viral free games where bots are allowed; Windows PC when needed.
★ looks and 🔥 viral are our estimates, not measurements. Status comes from our own test records (docs/*-task.md). Built by devtools/next_games/plan_100.py.</p>
<div class="cards">{"".join(f"<div class='card'><b>{v}</b>{k}</div>" for k, v in cards)}</div>
<div class="bar">Show: <select id="w"><option value="">everywhere</option><option>sandbox</option><option>windows</option></select>
<select id="s"><option value="">any status</option><option>planned</option><option>design</option><option>runs here</option><option>passed</option><option>blocked</option><option>failed</option><option>paused</option></select>
<input id="q" placeholder="search…"></div>
<table><thead><tr><th>#</th><th>Game</th><th>Where</th><th>How our AI connects</th><th>Looks</th><th>Viral</th><th>Status</th><th>Licence</th><th>Notes</th></tr></thead>
<tbody id="t">{"".join(tr)}</tbody></table>
<script>
const f=()=>{{const w=document.getElementById('w').value,s=document.getElementById('s').value,q=document.getElementById('q').value.toLowerCase();
for(const r of document.querySelectorAll('#t tr')){{r.style.display=(!w||r.dataset.where===w)&&(!s||r.dataset.status===s)&&(!q||r.textContent.toLowerCase().includes(q))?'':'none'}}}};
['w','s','q'].forEach(i=>document.getElementById(i).addEventListener('input',f));
</script></body></html>
"""


def scout_page(rows: list[dict]) -> str:
    """Embed the plan so a local checkout works without a web server."""
    data = json.dumps(rows, ensure_ascii=False, indent=2).replace("<", r"\u003c")
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta name="referrer" content="no-referrer">
<title>Game Scout · BOT-MMORPG-AI</title>
<link rel="stylesheet" href="scout.css">
<body>
<script id="plan" type="application/json">{data}</script>
<script src="previews.js"></script>
<script src="scout.js"></script>
</body></html>
"""


def main() -> None:
    rows = build()
    assert len(rows) == 100, len(rows)
    (HERE / "plan_100.json").write_text(
        json.dumps(
            {"schema": "game-plan.v1", "games": rows}, indent=1, ensure_ascii=False
        )
        + "\n"
    )
    (HERE / "plan.html").write_text(page(rows))
    (HERE / "scout.html").write_text(scout_page(rows), encoding="utf-8")
    print(f"{len(rows)} games -> plan_100.json + plan.html + scout.html")


if __name__ == "__main__":
    main()
