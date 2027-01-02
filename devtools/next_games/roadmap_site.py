"""Build the public roadmap with watch links and compact planning lists."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

PILL = {"available": ("Available now", "green"), "in_development": ("In development", "gold"),
        "coming_next": ("Coming next", ""), "completed": ("Test passed", "green"), "planned": ("Planned", "")}  # fmt: skip

# Simple groups for players: (group, icon, colour, genres of the registry)
GROUPS = [
    ("Shooters", "🎯", "#ff5470", ("shooter", "arena shooter", "shooter 2D", "shooter/RTS", "arena 2D")),
    ("Racing & driving", "🏁", "#ffb020", ("racing", "driving", "vehicle sim")),
    ("Strategy", "🏰", "#7c6cff", ("strategy", "tycoon", "factory")),
    ("Flying & space", "🚀", "#22b8ff", ("flying", "space", "drone/driving")),
    ("Adventure", "🗡️", "#2fd68b", ("roguelike", "survival", "action", "platformer", "RPG/MMO", "RPG", "MMO")),
    ("Puzzle & board", "♟️", "#ff7ad9", ("chess", "go", "puzzle", "board")),
    ("AI playgrounds", "🤖", "#19d3c5", ()),  # everything else
]  # fmt: skip

# The roadmap shows only these planned games; planned.html has them all.
TOP_PICKS = {
    "Teeworlds / DDNet": "Tiny fighters with grappling hooks",
    "CARLA": "A whole city to drive in",
    "Unvanquished": "Humans against aliens",
    "OpenRA": "Classic base building and tanks",
    "Vega Strike": "Trade and fight between the stars",
    "MegaGlest": "Magic against machines",
    "Extreme Tux Racer": "Slide down snowy mountains",
    "Cube 2 Sauerbraten": "Fast arena fights",
}


def group(genre: str) -> tuple:
    return next((g for g in GROUPS if genre in g[3]), GROUPS[-1])


def games_of(doc: dict) -> list:
    """A planned variant of a game that is already available is not listed a second time."""
    have = {r["title"] for r in doc["games"] if r["section"] == "available"}
    return [
        r
        for r in doc["games"]
        if r["section"] != "planned" or r["title"].split(" (")[0] not in have
    ]


ART = Path(__file__).resolve().parents[2] / "docs" / "images" / "planned"


def poster(r: dict, line: str = "") -> str:
    """A cover for a game we have no picture of yet: original concept art when we have it, else an icon and a colour.

    The art never contains text, logos or real screenshots; the name and the group are normal text on top of it.
    """
    name, icon, colour, _ = group(r["genre"])
    title = r["title"].split(" (")[0]
    art = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") + ".jpg"
    if (ART / art).exists():
        pic, cls = (
            f'<img loading="lazy" src="images/planned/{art}" alt="" width="480" height="270"><em>Concept art</em>',
            "poster art",
        )
    else:
        pic, cls = f'<b aria-hidden="true">{icon}</b>', "poster"
    sub = f"<p>{html.escape(line)}</p>" if line else ""
    return (f'<article class="{cls}" data-genre="{html.escape(name)}" style="--c:{colour}">{pic}'
            f"<small>{html.escape(name)}</small><h3>{html.escape(title)}</h3>{sub}</article>")  # fmt: skip


def _img(r: dict) -> str:
    if r.get("cover"):
        return f'<img loading="lazy" src="{html.escape(r["cover"])}" alt="" width="640" height="360">'
    if not r["image"]:
        return ""
    return f'<img loading="lazy" src="images/roadmap/{html.escape(r["image"][4:])}" alt="{html.escape(r["title"])} gameplay">'


# Resolve completed games at build time so images and watch links are present
# even before the client fetches the catalog. Only published clips get links.
COMPLETED_IDS = {
    "0 A.D.": "0ad-bot",
    "Battle for Wesnoth": "wesnoth-picker",
    "Battlesnake": "battlesnake-bot",
    "ConnectX": "connectx-bot",
    "Hungry Geese": "hungry-geese-bot",
    "Lux AI 2021": "lux-ai-2021-bot",
    "Lux AI S3": "lux-ai-s3-bot",
    "Mindustry": "mindustry-bot",
    "Naev": "naev-bot",
    "Neural MMO": "neural-mmo-bot",
    "Planet Wars": "planet-wars-bot",
    "Robocode Tank Royale": "robocode-bot",
    "Rock Paper Scissors": "rps-bot",
    "Screeps": "screeps-bot",
}


def completed_games(rows: list, docs: Path) -> list:
    path = docs / "games" / "catalog.json"
    if not path.is_file():
        return rows
    catalog = json.loads(path.read_text(encoding="utf-8"))
    by_id = {game["id"]: game for game in catalog["games"]}
    result = []
    for row in rows:
        game = by_id.get(row.get("store") or COMPLETED_IDS.get(row["title"]))
        if game:
            cover = game.get("cover_small") or game.get("cover")
            if cover and not (docs / cover).is_file():
                cover = game.get("cover")
            row = dict(row, cover=cover)
            if game.get("tutorial") or any(m.get("src") for m in game.get("media", [])):
                row["store"] = game["id"]
        result.append(row)
    return result


def capsule(r: dict) -> str:
    label, cls = PILL[r["section"]]
    extra = (
        f'<p class="hl">🏆 {html.escape(r["headline"])}</p>' if r["headline"] else ""
    )
    tags = f'<span class="tag">{html.escape(r["genre"])}</span>'
    if r["badge"]:
        tags += f'<span class="tag">{html.escape(r["badge"])}</span>'
    inner = (f'<div class="img">{_img(r)}</div><div class="b"><h3>{html.escape(r["title"])}</h3>'
             f'<div class="tags"><span class="pill {cls}">{label}</span>{tags}</div>{extra}</div>')  # fmt: skip
    g = html.escape(r["genre"])
    if r.get("store"):
        return f'<a class="cap" href="games.html?watch={html.escape(r["store"])}" data-genre="{g}">{inner}</a>'
    return f'<div class="cap" data-genre="{g}">{inner}</div>'


def planned_page(doc: dict) -> str:
    """Every planned game on its own page, with search and simple groups."""
    rows = [r for r in games_of(doc) if r["section"] == "planned"]
    sizes = {g[0]: sum(group(r["genre"])[0] == g[0] for r in rows) for g in GROUPS}
    chips = f'<button aria-pressed="true" data-g="">All <i>{len(rows)}</i></button>' + "".join(
        f'<button aria-pressed="false" data-g="{html.escape(g)}">{icon} {html.escape(g)} <i>{sizes[g]}</i></button>'
        for g, icon, _c, _k in GROUPS if sizes[g])  # fmt: skip
    order = [g[0] for g in GROUPS]
    rows.sort(key=lambda r: (order.index(group(r["genre"])[0]), r["title"].lower()))
    main = f"""<div class="crumbs" role="navigation" aria-label="Breadcrumb"><a href="roadmap.html">Roadmap</a><span> / </span><span>Planned games</span></div>
<section class="planned-head"><div class="tools"><h1>Planned games</h1>
<input type="search" id="planned-search" placeholder="Search planned games" aria-label="Search planned games"></div>
<p class="sub">Original concept art, not game screenshots · No release dates yet</p>
<div class="chips" id="chips">{chips}</div></section>
<p id="planned-empty" role="status" hidden>No matches. Try another name or group.</p>
<div class="posters small" id="planned-grid">{"".join(poster(r) for r in rows)}</div>"""
    return shell(
        "Planned games", "The free games on our list for the AI to learn next.", main
    )


SITE = "https://ruslanmv.com/BOT-MMORPG-AI/"


def shell(
    title: str, about: str, main: str, scripts: str = "", file: str = "planned.html"
) -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title} | BOT-MMORPG-AI</title>
<meta name="description" content="{about}">
<link rel="canonical" href="{SITE}{file}">
<meta property="og:title" content="{title} | BOT-MMORPG-AI">
<meta property="og:description" content="{about}">
<meta property="og:type" content="website">
<meta property="og:url" content="{SITE}{file}">
<meta property="og:image" content="{SITE}images/brand/share.jpg">
<meta name="twitter:card" content="summary_large_image">
<script defer src="site.js"></script>
<link rel="icon" type="image/png" sizes="128x128" href="images/brand/logo-a.png">
<link rel="stylesheet" href="brand.css">
<link rel="stylesheet" href="games/cinema.css"></head><body class="road">
<nav class="top"><div class="wrap">
<a class="brand" href="index.html"><img class="bot-logo" src="images/brand/logo-a.png" alt="" width="40" height="40"><span>BOT-MMORPG-<b>AI</b></span></a>
<a href="games.html">Game Library</a><a href="roadmap.html" aria-current="page">Roadmap</a>
<a class="download" href="https://github.com/ruslanmv/BOT-MMORPG-AI/releases">↓ Download</a>
</div></nav>
<main class="wrap">
{main}
<footer style="text-align:center;padding:40px 20px;color:var(--text-dim);font-size:14px">Games belong to their creators and are never bundled. Plans can change.
<br><a href="index.html">Home</a> &middot; <a href="games.html">Game Library</a> &middot; <a href="https://github.com/ruslanmv/BOT-MMORPG-AI">GitHub</a> &middot; <a href="privacy.html">Privacy</a></footer>
</main>
{scripts}<script src="games/roadmap.js" defer></script>
</body></html>
"""


def page(doc: dict, sections: list, docs: Path) -> str:
    from collections import Counter

    rows = games_of(doc)
    c = Counter(r["section"] for r in rows)
    shelves = []
    for key, name, sub in sections:
        if key == "completed":
            sub = (
                "These games passed testing. Select a cover to watch a published video."
            )
        items = [r for r in rows if r["section"] == key]
        if not items:
            continue
        if key in ("planned", "coming_next", "in_development"):
            nav = ""
            if key == "planned":
                name, sub = (
                    "Planned: our top picks",
                    "Original concept art, not game screenshots. Plans can change.",
                )
                by_title = {r["title"]: r for r in items}
                cards = "".join(
                    poster(by_title[t], line)
                    for t, line in TOP_PICKS.items()
                    if t in by_title
                )
                nav = f'<a class="btn btn-secondary all" href="planned.html">See all {len(items)} planned games →</a>'
            else:
                sub = (
                    "Concept art for the game now in development."
                    if key == "in_development"
                    else "Concept art for the next games in line."
                )
                cards = "".join(poster(r) for r in items)
            body = f'<div class="posters">{cards}</div>'
        else:
            if key == "completed":
                items = completed_games(items, docs)
            body = f'<div class="row" id="row-{key}">{"".join(capsule(r) for r in items)}</div>'
            nav = (f'<div class="nav"><button aria-label="Scroll left" data-row="row-{key}" data-d="-1">‹</button>'
                   f'<button aria-label="Scroll right" data-row="row-{key}" data-d="1">›</button></div>')  # fmt: skip
        count = "" if key == "planned" else f' <span class="pill">{len(items)}</span>'
        shelves.append(f'<section class="shelf{" slide" if key in ("available", "completed") else ""}" id="{key}"><div class="shelf-head"><div><h2>{name}{count}</h2>'
                       f'<p class="sub">{sub}</p></div>{nav}</div>{body}</section>')  # fmt: skip
    stats = "".join(f'<a href="{"planned.html" if k == "planned" else "#" + k}"><b>{c.get(k, 0)}</b>{label}</a>'  for k, label in (
        ("available", "available now"), ("in_development", "in development"), ("coming_next", "coming next"),
        ("completed", "tests passed"), ("planned", "planned")))  # fmt: skip
    main = f"""<section id="watch-panel" aria-label="Watch"><div class="section-inner"></div></section>
<div id="browse"><section class="hero-rm">
<h1>Game roadmap</h1><p>Follow each game from planning to offline testing and release. Plans can change.</p>
<div class="stats">{stats}</div>
<a class="spot" href="games.html?watch=flightgear-play">
<img src="images/catalog/flightgear-play.jpg" alt="" width="1280" height="720" fetchpriority="high">
<div><small>Featured tutorial</small><strong>FlightGear</strong>
<p>Can AI keep a plane level through gusts of wind?</p>
<span>▶ &nbsp; Watch tutorial &nbsp; · &nbsp; 2:16</span></div></a></section>
{"".join(shelves)}</div>"""
    return shell("Game Roadmap", "The free games our AI plays, learns and gets tested in: available now, in development and coming next.", main,
                 '<script src="games/gallery.js" defer></script>\n<script src="games/recommend.js" defer></script>\n<script src="games/store.js" defer></script>\n', file="roadmap.html")  # fmt: skip
