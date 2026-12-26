"""Build the public roadmap with watch links and compact planning lists."""

from __future__ import annotations

import html
from pathlib import Path

PILL = {"available": ("Available now", "green"), "in_development": ("In development", "gold"),
        "coming_next": ("Coming next", ""), "completed": ("Test passed", "green"), "planned": ("Planned", "")}  # fmt: skip

def _img(r: dict) -> str:
    if not r["image"]:
        return ""
    return f'<img loading="lazy" src="images/roadmap/{html.escape(r["image"][4:])}" alt="{html.escape(r["title"])} gameplay">'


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


def page(doc: dict, sections: list, docs: Path) -> str:
    from collections import Counter

    c = Counter(r["section"] for r in doc["games"])
    rows = doc["games"]
    shelves = []
    for key, name, sub in sections:
        if key == "completed":
            sub = "These games passed testing. Select a cover to watch a published video."
        items = [r for r in rows if r["section"] == key]
        if not items:
            continue
        if key == "planned":
            chips = '<button aria-pressed="true" data-g="">All</button>' + "".join(
                f'<button aria-pressed="false" data-g="{html.escape(g)}">{html.escape(g)}</button>'
                for g in sorted({r["genre"] for r in items}))  # fmt: skip
            body = f'<div class="chips" id="chips">{chips}</div><div class="grid-rm" id="planned-grid">{"".join(capsule(r) for r in items)}</div>'
            nav = ""
        else:
            body = f'<div class="row" id="row-{key}">{"".join(capsule(r) for r in items)}</div>'
            nav = (f'<div class="nav"><button aria-label="Scroll left" data-row="row-{key}" data-d="-1">‹</button>'
                   f'<button aria-label="Scroll right" data-row="row-{key}" data-d="1">›</button></div>')  # fmt: skip
        shelves.append(f'<section class="shelf" id="{key}"><div class="shelf-head"><div><h2>{name} <span class="pill">{len(items)}</span></h2>'
                       f'<p class="sub">{sub}</p></div>{nav}</div>{body}</section>')  # fmt: skip
    stats = "".join(f'<a href="#{k}"><b>{c.get(k, 0)}</b>{label}</a>'  for k, label in (
        ("available", "available now"), ("in_development", "in development"), ("coming_next", "coming next"),
        ("completed", "tests passed"), ("planned", "planned")))  # fmt: skip
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Game Roadmap | BOT-MMORPG-AI</title>
<meta name="description" content="The free games our AI plays, learns and gets tested in: available now, in development and coming next.">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🗺️</text></svg>">
<link rel="stylesheet" href="games/cinema.css"></head><body class="road">
<nav class="top"><div class="wrap">
<a class="brand" href="index.html"><i>▶</i> BOT-MMORPG-AI</a>
<a href="games.html">Game Library</a><a href="roadmap.html" aria-current="page">Roadmap</a>
<a class="download" href="https://github.com/ruslanmv/BOT-MMORPG-AI/releases">↓ Download</a>
</div></nav>
<main class="wrap">
<section id="watch-panel" aria-label="Watch"><div class="section-inner"></div></section>
<div id="browse"><section class="hero-rm">
<h1>Game roadmap</h1><p>Follow each game from planning to offline testing and release. Plans can change.</p>
<div class="stats">{stats}</div>
<a class="spot" href="games.html?watch=flightgear-play">
<img src="images/catalog/flightgear-play.jpg" alt="" width="1280" height="720" fetchpriority="high">
<div><small>Featured tutorial</small><strong>FlightGear</strong>
<p>Can AI keep a plane level through gusts of wind?</p>
<span>▶ &nbsp; Watch tutorial &nbsp; · &nbsp; 2:16</span></div></a></section>
{"".join(shelves)}
<footer style="text-align:center;padding:40px 20px;color:var(--text-dim);font-size:14px">Games belong to their creators and are never bundled. Plans can change.
<br><a href="index.html">Home</a> &middot; <a href="games.html">Game Library</a> &middot; <a href="https://github.com/ruslanmv/BOT-MMORPG-AI">GitHub</a></footer>
</div></main>
<script src="games/gallery.js" defer></script>
<script src="games/roadmap.js" defer></script>
<script src="games/store.js" defer></script>
</body></html>
"""
