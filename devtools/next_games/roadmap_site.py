"""Steam-style Game Roadmap page for the website (docs/roadmap.html), built by public_roadmap.py --site.

Hero carousel (big 16:9 screenshot + side panel + thumbnails, auto-rotates unless the visitor prefers
reduced motion), shelves of large capsules per section with arrow scrolling and hover zoom, and a
planned-games grid with genre chips. Uses the site's own style (copied from docs/games.html). Every value
comes from the allowlisted public roadmap data; only our own captures are used as images.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

CSS = """
.sf{max-width:1240px;margin:0 auto;padding:0 20px}
.hero-rm{padding:112px 0 18px}
.hero-rm .kick{color:var(--cyan);font-weight:700;letter-spacing:.12em;font-size:12px;text-transform:uppercase}
.hero-rm h1{font-size:clamp(30px,4vw,46px);color:var(--text-bright);margin:6px 0 4px}
.hero-rm p.lead{color:var(--text-dim);max-width:760px}
.carousel{display:grid;grid-template-columns:minmax(0,2.1fr) minmax(260px,1fr);background:#0f1726;border:1px solid var(--border);border-radius:14px;overflow:hidden;margin-top:18px;box-shadow:0 20px 60px rgba(0,0,0,.45)}
.carousel .shot{position:relative;aspect-ratio:16/9;background:#05080f}
.carousel .shot img{width:100%;height:100%;object-fit:cover;display:block}
.carousel .side{padding:20px 22px;display:flex;flex-direction:column;gap:10px}
.carousel h2{font-size:26px;color:var(--text-bright);margin:0}
.carousel .thumbs{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:auto}
.carousel .thumbs img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:6px;opacity:.55;cursor:pointer;transition:opacity .2s}
.carousel .thumbs img.on,.carousel .thumbs img:hover{opacity:1;outline:2px solid var(--cyan)}
.arrow{position:absolute;top:50%;transform:translateY(-50%);background:rgba(0,0,0,.55);border:1px solid rgba(255,255,255,.2);color:#fff;width:40px;height:56px;border-radius:8px;cursor:pointer;font-size:22px}
.arrow.l{left:10px}.arrow.r{right:10px}
.dots{display:flex;gap:6px;justify-content:center;margin:10px 0 0}.dots button{width:26px;height:6px;border-radius:3px;border:0;background:#2a3446;cursor:pointer}.dots button.on{background:var(--cyan)}
.pill{display:inline-block;font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;background:rgba(0,240,255,.12);color:var(--cyan);border:1px solid rgba(0,240,255,.3)}
.pill.gold{background:rgba(255,215,0,.12);color:var(--gold);border-color:rgba(255,215,0,.3)}
.pill.green{background:rgba(34,197,94,.12);color:var(--green);border-color:rgba(34,197,94,.35)}
.tags{display:flex;flex-wrap:wrap;gap:6px}.tag{font-size:12px;color:#c7d2e3;background:#1b2638;border-radius:4px;padding:2px 8px}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0 6px}
.stats div{background:var(--bg-glass);border:1px solid var(--border);border-radius:10px;padding:8px 16px}.stats b{color:var(--gold);font-size:22px;margin-right:6px}
.shelf{padding:26px 0 8px}.shelf-head{display:flex;align-items:end;justify-content:space-between;gap:12px;margin-bottom:10px}
.shelf h2{font-size:22px;color:var(--text-bright);margin:0}.shelf .sub{color:var(--text-dim);font-size:14px;margin:2px 0 0}
.shelf .nav{display:flex;gap:6px}.shelf .nav button{background:#1b2638;border:1px solid #2c3a52;color:#fff;border-radius:6px;width:36px;height:32px;cursor:pointer}
.row{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(280px,320px);gap:14px;overflow-x:auto;scroll-snap-type:x mandatory;padding-bottom:10px;scrollbar-width:thin}
.cap{scroll-snap-align:start;background:#121b2b;border:1px solid #223047;border-radius:10px;overflow:hidden;color:inherit;display:block;transition:transform .2s,box-shadow .2s,border-color .2s}
.cap:hover,.cap:focus-visible{transform:translateY(-4px);border-color:var(--cyan);box-shadow:0 12px 30px rgba(0,240,255,.12);outline:none}
.cap .img{aspect-ratio:16/9;overflow:hidden;background:#0b111c}
.cap img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .35s}.cap:hover img{transform:scale(1.06)}
.cap .ph{height:100%;display:flex;align-items:center;justify-content:center;color:#6d7f99;font-size:13px;background:linear-gradient(135deg,#131c2a,#1b2638)}
.cap .b{padding:10px 12px 12px}.cap h3{font-size:16px;color:var(--text-bright);margin:0 0 6px}
.cap .hl{color:var(--green);font-size:13px;margin-top:6px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 12px}.chips button{background:#1b2638;border:1px solid #2c3a52;color:#dbe4f2;border-radius:999px;padding:6px 14px;cursor:pointer;font:inherit;font-size:13px}
.chips button[aria-pressed=true]{background:var(--cyan);color:#06212a;border-color:var(--cyan)}
.grid-rm{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}
@media (max-width:860px){.carousel{grid-template-columns:1fr}.carousel .thumbs{display:none}}
@media (prefers-reduced-motion:reduce){.cap,.cap img{transition:none}}
"""

PILL = {"available": ("Available now", "green"), "in_development": ("In development", "gold"),
        "coming_next": ("Coming next", ""), "completed": ("Test passed", "green"), "planned": ("Planned", "")}  # fmt: skip

JS = """
(function(){
  var S=JSON.parse(document.getElementById('slides').textContent), i=0, timer=null;
  var reduce=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var $=function(id){return document.getElementById(id)};
  function esc(t){var d=document.createElement('div');d.textContent=t==null?'':t;return d.innerHTML}
  $('car-thumbs').innerHTML=S.slice(0,4).map(function(s,k){return '<img src="'+esc(s.card)+'" alt="" data-k="'+k+'">'}).join('');
  $('car-dots').innerHTML=S.map(function(s,k){return '<button aria-label="'+esc(s.t)+'" data-k="'+k+'"></button>'}).join('');
  function show(k){ i=(k+S.length)%S.length; var s=S[i];
    $('car-img').src=s.img; $('car-img').alt=s.t+' gameplay'; $('car-title').textContent=s.t; $('car-status').textContent=s.s;
    $('car-tags').innerHTML='<span class="tag">'+esc(s.g)+'</span>'; $('car-hl').textContent=s.hl?('🏆 '+s.hl):'';
    var b=$('car-btn'); if(s.store){b.href='games.html#game='+s.store;b.textContent='Open store page'}else{b.href='games.html';b.textContent='Open the Game Library'}
    [].forEach.call(document.querySelectorAll('#car-dots button'),function(d,k){d.className=k===i?'on':''});
    [].forEach.call(document.querySelectorAll('#car-thumbs img'),function(d,k){d.className=k===i?'on':''}); }
  function start(){ if(!reduce){ clearInterval(timer); timer=setInterval(function(){show(i+1)},6000) } }
  $('car-prev').onclick=function(){show(i-1);start()}; $('car-next').onclick=function(){show(i+1);start()};
  $('car').addEventListener('click',function(e){var k=e.target.getAttribute('data-k'); if(k!==null){show(+k);start()}});
  $('car-dots').addEventListener('click',function(e){var k=e.target.getAttribute('data-k'); if(k!==null){show(+k);start()}});
  if(S.length){show(0);start()} else {$('car').style.display='none'}
  [].forEach.call(document.querySelectorAll('.shelf .nav button'),function(b){ b.onclick=function(){ var r=$(b.dataset.row); r.scrollBy({left:(+b.dataset.d)*r.clientWidth*0.9,behavior:reduce?'auto':'smooth'}) } });
  var chips=$('chips'); if(chips) chips.addEventListener('click',function(e){ var g=e.target.getAttribute('data-g'); if(g===null) return;
    [].forEach.call(chips.querySelectorAll('button'),function(x){x.setAttribute('aria-pressed',x===e.target?'true':'false')});
    [].forEach.call(document.querySelectorAll('#planned-grid .cap'),function(c){c.style.display=(!g||c.dataset.genre===g)?'':'none'}) });
})();
"""


def _img(r: dict) -> str:
    if not r["image"]:
        return '<div class="ph">Gameplay preview coming soon</div>'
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
        return f'<a class="cap" href="games.html#game={html.escape(r["store"])}" data-genre="{g}">{inner}</a>'
    return f'<div class="cap" tabindex="0" data-genre="{g}">{inner}</div>'


def page(doc: dict, sections: list, docs: Path) -> str:
    from collections import Counter

    games_html = (docs / "games.html").read_text(encoding="utf-8")
    style = games_html[
        games_html.index("<style>") : games_html.index("</style>") + len("</style>")
    ]
    c = Counter(r["section"] for r in doc["games"])
    rows = doc["games"]
    feat = [
        r
        for r in rows
        if r["section"] in ("in_development", "coming_next") and r["image"]
    ]
    feat += [
        r for r in rows if r["section"] == "available" and r["image"] and not r["badge"]
    ]
    slides = json.dumps([{"t": r["title"], "g": r["genre"], "s": PILL[r["section"]][0],
                          "img": "images/roadmap/" + r["image"][4:].replace(".jpg", "-hd.jpg"),
                          "card": "images/roadmap/" + r["image"][4:], "hl": r["headline"], "store": r.get("store")}
                         for r in feat[:8]]).replace("<", "\\u003c")  # fmt: skip
    shelves = []
    for key, name, sub in sections:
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
    navlinks = "".join(f'<a href="#{k}">{n}</a>' for k, n, _ in sections if c.get(k))
    stats = "".join(f"<div><b>{c.get(k, 0)}</b>{label}</div>" for k, label in (
        ("available", "available now"), ("in_development", "in development"), ("coming_next", "coming next"),
        ("completed", "tests passed"), ("planned", "planned")))  # fmt: skip
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Game Roadmap | BOT-MMORPG-AI</title>
<meta name="description" content="The free games our AI plays, learns and gets tested in: available now, in development and coming next.">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🗺️</text></svg>">
{style}<style>{CSS}</style></head><body>
<nav><div class="inner"><a class="logo" href="index.html" style="text-decoration:none">BOT-MMORPG-AI</a>
<div class="links">{navlinks}<a href="games.html">Game Library</a></div>
<a class="nav-cta" href="https://github.com/ruslanmv/BOT-MMORPG-AI/releases">Download</a></div></nav>
<main class="sf">
<section class="hero-rm"><div class="kick">Game Roadmap · Free games · Honest tests</div>
<h1>What Our AI Plays Next</h1>
<p class="lead">Every game here is free. Our AI only plays where bots are allowed: offline, on our own servers or in official bot arenas. Every result comes from a real test on games it had never seen. No dates until they are sure.</p>
<div class="stats">{stats}</div>
<div class="carousel" id="car" aria-roledescription="carousel"><div class="shot"><img id="car-img" alt="">
<button class="arrow l" id="car-prev" aria-label="Previous game">‹</button><button class="arrow r" id="car-next" aria-label="Next game">›</button></div>
<div class="side"><div><span class="pill gold" id="car-status"></span></div><h2 id="car-title"></h2><div class="tags" id="car-tags"></div>
<p class="hl" id="car-hl" style="color:var(--green)"></p><div><a class="btn btn-primary" id="car-btn" href="games.html">Open the Game Library</a></div>
<div class="thumbs" id="car-thumbs"></div></div></div><div class="dots" id="car-dots"></div></section>
{"".join(shelves)}
<footer style="text-align:center;padding:40px 20px;color:var(--text-dim);font-size:14px">Games belong to their creators and are never bundled. Plans can change.
<br><a href="index.html">Home</a> &middot; <a href="games.html">Game Library</a> &middot; <a href="https://github.com/ruslanmv/BOT-MMORPG-AI">GitHub</a></footer>
</main>
<script id="slides" type="application/json">{slides}</script>
<script>{JS}</script>
</body></html>
"""
