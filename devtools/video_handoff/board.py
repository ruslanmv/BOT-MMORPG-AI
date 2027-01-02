"""Generate a private, standalone release board from local decisions and an optional ML task CSV."""

from __future__ import annotations

import argparse
import csv
import json
from html import escape
from pathlib import Path

from devtools.video_handoff.release_filter import game_report

COLUMNS = [
    "Candidate",
    "Game or environment",
    "Player objective",
    "Local ML use screening, independent action weights",
]


def plans(path, games):
    """Match exact titles for policy context. Never transfer test results to another player."""
    lookup = {r["title"]: r for r in games}
    found = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for record in csv.DictReader(stream):
            n, title, goal, check = [record[k].strip() for k in COLUMNS]
            if n in found or not (n.isdecimal() and title and goal and check):
                raise ValueError("Invalid or repeated player task")
            found.add(n)
            r = lookup.get(title)
            yield dict(
                number=n,
                title=title,
                objective=goal,
                screen=check,
                category=r["category"] if r else "unknown",
            )


def board(games, candidates=()):
    def card(r):
        def yes(k):
            return "Yes" if r[k] else "—"

        tags = [
            k
            for k in (
                "model_eligible",
                "video_eligible",
                "studio_ready",
                "editorial_only",
                "evidence_only",
                "youtube_upload",
                "youtube_monetize",
            )
            if r[k]
        ]
        if not r["video_eligible"]:
            tags.append("review")
        source = "<br>".join(map(escape, r["studio_ready"])) or "—"
        if r["editorial_only"]:
            source += (
                "<small>Score only · "
                + escape(", ".join(r["editorial_only"]))
                + "</small>"
            )
        if r["title"] == "AssaultCube":
            source += "<small>Commercial use requires explicit permission.</small>"
        if r["evidence_only"]:
            source += (
                "<small>Private evidence · "
                + escape(", ".join(r["evidence_only"]))
                + "</small>"
            )
        if r["youtube_upload"]:
            source += (
                "<small>Reviewed · " + escape(r["reviewed_source_id"]) + "</small>"
            )
        return f"""<tr data-tags="{" ".join(tags)}"><td><b>{escape(r["title"])}</b><small>{escape(r["game_id"])}</small></td>
<td>{yes("model_eligible")}</td><td>{yes("video_eligible")}</td><td>{source}</td>
<td>{yes("youtube_upload")}<small>{escape(r["youtube_reason"])}</small></td><td>{yes("youtube_monetize")}</td></tr>"""

    def task(r):
        tag = "missing" if r["category"] == "unknown" else "matched"
        if r["screen"] != "General checks":
            tag += " terms"
        return (
            '<tr data-tags="'
            + tag
            + '">'
            + "".join(
                "<td>" + escape(r[k]) + "</td>"
                for k in ("number", "title", "objective", "screen", "category")
            )
            + "</tr>"
        )

    candidates = list(candidates)
    keys = [
        ("model_eligible", "Model policy"),
        ("video_eligible", "Footage policy"),
        ("studio_ready", "Studio sources"),
        ("editorial_only", "Score only"),
        ("evidence_only", "Private evidence"),
        ("review", "No footage clearance"),
        ("youtube_upload", "Upload passed"),
        ("youtube_monetize", "Monetization passed"),
    ]

    def button(k, title, count):
        return f'<button type="button" value="{k}">{title} <b>{count}</b></button>'

    filters = button("", "All games", len(games)) + "".join(
        button(
            k,
            t,
            sum(
                bool(r[k]) if k != "review" else not r["video_eligible"] for r in games
            ),
        )
        for k, t in keys
    )
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BOT-MMORPG-AI · Release review</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:32px 4%;max-width:1450px;background:#f7f8fa;color:#172d40;font:15px/1.5 system-ui,sans-serif}
header{border-top:5px solid #0a8670}h1{font-size:clamp(28px,4vw,47px);letter-spacing:-.04em;margin:8px 0}
h2{font-size:24px;margin:12px 0}p{max-width:925px;margin:8px 0 15px}
small{display:block;color:#546879;font-size:13px;margin-top:3px}
nav,div{display:flex;flex-wrap:wrap;gap:7px;margin:12px 0}
input,button{padding:9px 13px;border:1px solid #b5c5ce;border-radius:6px;color:#213b4d;background:white;font:inherit}
input{width:min(100%,400px)}button{cursor:pointer;font-size:14px}
button b{margin-left:4px}button:hover,button[aria-pressed=true]{color:white;background:#096a5a}
article{overflow:auto;max-height:62vh;border:1px solid #dfe6ea;border-radius:7px;background:white}
table{width:100%;border-spacing:0;text-align:left;font-size:14px;min-width:800px}th,td{padding:12px;border-bottom:1px solid #ebeff2;vertical-align:top}
th{position:sticky;top:0;background:#163447;color:white}tr:nth-child(even){background:#f6faf9}output{color:#37556b;align-self:center}
[hidden]{display:none}
</style><header><p>BOT-MMORPG-AI &nbsp; / &nbsp; Offline review &nbsp; / &nbsp; Private working copy</p>
<h1>Players and YouTube videos</h1>
<p>Choose a game to investigate by filtering below. Policy columns reflect project records. Studio sources have matching local evidence. Upload and monetization require review of a specific final video. No button publishes anything.</p></header>
<nav><button aria-pressed="true" value="games">Game Scout</button>"""
    if candidates:
        html += '<button value="tasks">ML player plan</button>'
    html += f"""</nav><div><input type="search" aria-label="Search current view" placeholder="Search a game, model or task"><output aria-live="polite"></output></div>
<section id="games"><div>{filters}</div>
<article><table><thead><tr><th>Game</th><th>Model policy</th><th>Footage policy</th><th>Studio sources</th><th>Upload</th><th>Monetization</th></tr></thead>
<tbody>{"".join(map(card, games))}</tbody></table></article>
<p><small>A dash means no positive decision. Source IDs refer to specific bots or models, including perception models. Match the exact player before describing what it does. Verify the rights to footage, audio and artwork separately.</small></p></section>"""
    if candidates:
        html += f"""<section id="tasks" hidden><p>Each row is one proposed capability. A title match gives the registry category only. An existing classifier or video does not certify another player.</p>
<div><button value="">All tasks</button><button value="matched">Registry match</button><button value="missing">Missing record</button><button value="terms">Special use terms</button></div>
<article><table><thead><tr><th>#</th><th>Game</th><th>Goal</th><th>ML use review</th><th>Registry category</th></tr></thead><tbody>{"".join(map(task, candidates))}</tbody></table></article></section>"""
    return (
        html
        + """<script>
const search=document.querySelector('input');let panel=document.querySelector('section'),tag='';
function update(){
 const rows=[...panel.querySelectorAll('tbody tr')];let seen=0;
 for(const r of rows){
 r.hidden=(tag&&!r.dataset.tags.split(' ').includes(tag))||!r.textContent.toLowerCase().includes(search.value.trim().toLowerCase());
 if(!r.hidden)seen++;
 }
 panel.querySelector('article').scrollTop=0;
 document.querySelector('output').textContent=seen+' of '+rows.length+' '+(panel.id==='games'?'games':'tasks');
 for(const b of panel.querySelectorAll('button'))b.setAttribute('aria-pressed',String(tag===b.value));
}
for(const b of document.querySelectorAll('button'))b.onclick=()=>{
 if(b.closest('nav')){
 panel.hidden=true;panel=document.getElementById(b.value);panel.hidden=false;search.value='';tag='';
 for(const tab of document.querySelectorAll('nav button'))tab.setAttribute('aria-pressed',String(tab===b));
 }else{tag=b.value}
 update()
};
search.oninput=update;update();
</script></html>"""
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--candidates", type=Path, default=Path(__file__).with_name("player-plan.csv")
    )
    parser.add_argument("--review", type=Path)
    parser.add_argument("--video", type=Path)
    args = parser.parse_args()
    if bool(args.review) != bool(args.video):
        parser.error("Use --review and --video together")
    review = json.loads(args.review.read_text(encoding="utf-8")) if args.review else None
    if args.review and not isinstance(review, dict):
        parser.error("Expected one JSON review object")
    games = game_report(review=review, video=args.video)
    tasks = plans(args.candidates, games) if args.candidates else []
    args.out.write_text(board(games, tasks), encoding="utf-8")


if __name__ == "__main__":
    main()
