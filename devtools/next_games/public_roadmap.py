"""Build the public Game Roadmap (draft for owner review) from registry.json through an allowlist.

Only fields in PUBLIC_FIELDS are copied, only games that pass `is_public_game`, and only our own
captures are used as images (copied next to the page). No paths, logs, job ids, blockers, internal
notes, external research images, model downloads that aren't in the public Game Library, or dates.
Output: devtools/next_games/public/{roadmap.html, roadmap.json, img/} - NOT under docs/, so nothing
is published until the owner approves and moves it.

  python3 devtools/next_games/public_roadmap.py
"""

from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "public"
PUBLIC_FIELDS = (
    "id",
    "title",
    "genre",
    "section",
    "where",
    "headline",
    "badge",
    "image",
    "store",
)
SECTIONS = [
    (
        "available",
        "Available now",
        "AI models and players available from the Game Library.",
    ),
    (
        "in_development",
        "Currently in development",
        "Our AI is working on these right now.",
    ),
    ("coming_next", "Coming next", "Next in line once the current work is done."),
    (
        "completed",
        "Recently completed",
        "Our AI passed its test in these games; videos and downloads come later.",
    ),
    ("planned", "Planned games", "On our list. Plans can change; no dates yet."),
]
LIBRARY = "https://ruslanmv.com/BOT-MMORPG-AI/games.html"
try:
    import registry as _registry

    STORE = dict(
        _registry.CATALOG
    )  # plan title -> Game Library store id (public pages only)
except Exception:  # noqa: BLE001
    STORE = {}


def is_public_game(g: dict) -> bool:
    # publishing guardrail (rights.py): only distribution-eligible games appear on any public page
    if g.get("rights", {}).get("category") != "distribution_eligible":
        return False
    if (
        g["licence"] == "commercial"
        or "observe only" in g["connects"]
        or "watch only" in g["title"]
    ):
        return False  # never promote games we may only watch
    return True


def section(g: dict) -> str:
    if g["release"]["status"] in ("AVAILABLE", "PUBLISHED"):
        return "available"
    if g["development"]["active_job"] or g["development"]["stage"] in (
        "DEVELOPING",
        "TRAINING",
        "EVALUATING",
        "INSTALLING",
    ):
        return "in_development"
    if g["evaluation"]["status"] == "PASSED":
        return "completed"
    if g["development"]["stage"] == "QUEUED":
        return "coming_next"
    if g["evaluation"]["status"] == "FAILED" or g["development"]["stage"] in (
        "BLOCKED",
        "PAUSED",
    ):
        return ""  # not shown: no public promises on failed/blocked work
    return "planned"


def public_image(g: dict, img_dir: Path | None) -> str | None:
    for s in g["media"]["screenshots"]:
        if s.get("kind") == "own" and s.get("ok") and s.get("public_ok"):
            src = HERE.parents[1] / s["path"]
            card = src.with_name(src.stem + "_card.jpg")
            use = card if card.exists() else src
            name = f"{g['game_id']}.jpg"
            if (
                img_dir is not None
            ):  # only the page builders write files; build() stays read-only
                shutil.copyfile(use, img_dir / name)
                shutil.copyfile(
                    src, img_dir / f"{g['game_id']}-hd.jpg"
                )  # full size for the hero
            return f"img/{name}"
    return None


def build(write_images: bool = False) -> dict:
    reg = json.loads((HERE / "registry.json").read_text(encoding="utf-8"))
    img_dir = None
    if write_images:
        if OUT.exists():
            shutil.rmtree(OUT)
        (OUT / "img").mkdir(parents=True)
        img_dir = OUT / "img"
    games = []
    for g in reg["games"]:
        if not is_public_game(g):
            continue
        sec = section(g)
        if not sec:
            continue
        headline = None
        if sec == "available":
            headline = g["model"].get(
                "verdict"
            )  # the published model card's fresh-test score only
        row = {"id": g["game_id"], "title": g["title"], "genre": g["genre"], "section": sec,
               "store": STORE.get(g["title"]) if sec == "available" else None,
               "where": "PC" if g["platform"] == "windows" else "PC (Linux & Windows)",
               "headline": headline, "badge": "Test world" if g["model"].get("audience") == "dev" else None, "image": public_image(g, img_dir)}  # fmt: skip
        games.append({k: row[k] for k in PUBLIC_FIELDS})
    games.sort(key=lambda r: (r["badge"] is not None, r["title"]))
    return {
        "schema": "public-roadmap.v1",
        "status": "DRAFT - awaiting owner approval",
        "games": games,
    }


def card(r: dict) -> str:
    img = (f'<img loading="lazy" src="{html.escape(r["image"])}" alt="{html.escape(r["title"])} gameplay">'
           if r["image"] else '<div class="ph">Gameplay preview coming soon</div>')  # fmt: skip
    head = f'<p class="hl">{html.escape(r["headline"])}</p>' if r["headline"] else ""
    if r["badge"]:
        head += f'<span class="badge">{html.escape(r["badge"])}</span>'
    return f'<article class="card">{img}<div class="b"><h3>{html.escape(r["title"])}</h3><p>{html.escape(r["genre"])}</p>{head}</div></article>'


def page(doc: dict) -> str:
    secs = []
    for key, name, sub in SECTIONS:
        rows = [r for r in doc["games"] if r["section"] == key]
        if rows:
            secs.append(
                f'<section><h2>{name}</h2><p class="sub">{sub}</p><div class="grid">{"".join(card(r) for r in rows)}</div></section>'
            )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Game Roadmap · BOT-MMORPG-AI</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#0b1019;color:#eff4ff;font:16px/1.5 system-ui,Arial,sans-serif}}
.draft{{background:#5a4510;color:#ffe08a;text-align:center;padding:6px;font-weight:700}}
header{{padding:40px 5vw 10px}}header h1{{margin:0;font-size:34px}}header p{{color:#9fb0c9;max-width:700px}}
section{{padding:10px 5vw 26px}}h2{{margin:10px 0 2px}}.sub{{color:#9fb0c9;margin:0 0 12px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}}
.card{{background:#131c2a;border:1px solid #223047;border-radius:12px;overflow:hidden;transition:transform .15s}}.card:hover{{transform:translateY(-3px)}}
.card img,.ph{{width:100%;aspect-ratio:16/9;object-fit:cover;display:block}}.ph{{display:flex;align-items:center;justify-content:center;color:#6d7f99;background:linear-gradient(135deg,#131c2a,#1b2638)}}
.b{{padding:10px 12px}}.b h3{{margin:0 0 2px;font-size:17px}}.b p{{margin:0;color:#9fb0c9;font-size:14px}}.b .hl{{color:#9ff0c9;margin-top:4px}}.badge{{display:inline-block;margin-top:6px;font-size:12px;padding:1px 8px;border-radius:9px;background:#223047;color:#cfe0f5}}
footer{{padding:20px 5vw 50px;color:#6d7f99;font-size:14px}}a{{color:#61e5cb}}</style></head><body>
<div class="draft">Draft for review, not published</div>
<header><h1>Game Roadmap</h1><p>The free games our AI plays, learns and gets tested in. Every result comes from a real test on games it had never seen. No release dates until they are confirmed.</p>
<p><a href="{LIBRARY}">Explore all games in the Game Library →</a></p></header>{"".join(secs)}
<footer>Games belong to their creators. Our AI only plays where bots are allowed: offline, on our own servers or in official bot arenas.</footer>
</body></html>
"""


def main() -> None:
    import sys

    if "--site" in sys.argv:
        doc = build_site()
        (OUT / "roadmap.json").write_text(
            json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
        )
        (OUT / "roadmap.html").write_text(page(doc), encoding="utf-8")
        print("docs/roadmap.html:", dict(counts(doc)))
        return
    doc = build(write_images=True)
    (OUT / "roadmap.json").write_text(
        json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
    )
    (OUT / "roadmap.html").write_text(page(doc), encoding="utf-8")
    from collections import Counter

    print(
        dict(Counter(r["section"] for r in doc["games"])),
        "images:",
        sum(1 for r in doc["games"] if r["image"]),
    )


# ---------------------------------------------------------------------------
# Website version: docs/roadmap.html in the site's own look (style copied from docs/games.html),
# images in docs/images/roadmap/. Goes live only when the owner releases ultimate to master.
# ---------------------------------------------------------------------------
DOCS = HERE.parents[1] / "docs"


def counts(doc: dict) -> dict:
    from collections import Counter

    return Counter(r["section"] for r in doc["games"])


def site_page(doc: dict) -> str:  # Steam-style store front, see roadmap_site.py
    import roadmap_site

    return roadmap_site.page(doc, SECTIONS, DOCS)


def build_site() -> dict:
    doc = build(write_images=True)
    img = DOCS / "images" / "roadmap"
    if img.exists():
        shutil.rmtree(img)
    img.mkdir(parents=True)
    for f in (OUT / "img").glob("*.jpg"):
        shutil.copyfile(f, img / f.name)
    import roadmap_site

    (DOCS / "roadmap.html").write_text(site_page(doc), encoding="utf-8")
    (DOCS / "planned.html").write_text(roadmap_site.planned_page(doc), encoding="utf-8")
    update_home(doc)
    return doc


START, END = (
    "<!-- ROADMAP:START (built by devtools/next_games/public_roadmap.py --site) -->",
    "<!-- ROADMAP:END -->",
)


def home_section(doc: dict) -> str:
    c = counts(doc)
    dev = [
        r
        for r in doc["games"]
        if r["section"] in ("in_development", "coming_next") and r["image"]
    ][:3]
    imgs = "".join(f'<img src="images/roadmap/{html.escape(r["image"][4:])}" alt="{html.escape(r["title"])}" width="240" '
                   f'loading="lazy" style="border-radius:12px;margin:4px">' for r in dev)  # fmt: skip
    return f"""{START}
<section id="roadmap" style="background:rgba(0,0,0,.2)">
  <div class="section-inner reveal" style="text-align:center">
    <span class="section-label gold">New &middot; Game Roadmap</span>
    <h2>What Our AI Plays Next</h2>
    <p class="section-desc" style="margin:0 auto">{c.get("available", 0)} games available now, {c.get("in_development", 0)} in development, {c.get("coming_next", 0)} coming next and {c.get("planned", 0)} planned. Every result comes from a real test.</p>
    <p style="margin:18px auto 0;max-width:820px">{imgs}</p>
    <a class="btn btn-primary" href="roadmap.html" style="margin-top:20px">See the Game Roadmap &rarr;</a>
    <a class="btn btn-secondary" href="benchmarks.html" style="margin-top:20px">How good are our AIs? &rarr;</a>
  </div>
</section>
{END}"""


def update_home(doc: dict) -> None:
    p = DOCS / "index.html"
    s = p.read_text(encoding="utf-8")
    block = home_section(doc)
    if START in s:
        s = s[: s.index(START)] + block + s[s.index(END) + len(END) :]
    else:  # first time: right after the Game Library section, nothing else changes
        anchor = s.index('<section id="library">')
        end = s.index("</section>", anchor) + len("</section>")
        s = s[:end] + "\n\n" + block + s[end:]
    p.write_text(s, encoding="utf-8")
    g = DOCS / "games.html"
    gs = g.read_text(encoding="utf-8")
    link = '<a href="roadmap.html">Roadmap</a>'
    if link not in gs:
        gs = gs.replace(
            '<a href="premium.html">Premium</a>',
            link + "\n      " + '<a href="premium.html">Premium</a>',
            1,
        )
        g.write_text(gs, encoding="utf-8")


if __name__ == "__main__":
    main()
