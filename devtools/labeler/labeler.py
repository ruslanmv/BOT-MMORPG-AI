"""Label pictures, by a person in the browser or by an AI through the connector (the owner, 2026-12-28: "a labeler, human and also
AI, for future sessions, compatible with the MCP server; the first page the instructions and one example picture"). Dev only;
pictures and answers stay on this PC.

    python devtools/labeler/labeler.py new   --task .dev-data/labels/walls --images FOLDER --question "..." \\
                                             --label "o|Open|she just walks" --label "c|Closed|stop, climb, fall, swim" --label "?|?|cannot say" \\
                                             [--instructions "..."] [--example PICTURE --example-label o --example-why "..."] [--most 200]
    python devtools/labeler/labeler.py serve --task DIR [--port 8767]     # the page: instructions + example first, then one picture at a time
    python devtools/labeler/labeler.py show  --task DIR                   # progress and the counts per label and per labeller
    python devtools/labeler/labeler.py export --task DIR [--by human|ai]  # item,label lines (the last answer of that labeller wins)

A task folder: task.json (question, labels, instructions, example) and answers.jsonl (one line per answer: item, label, by, t).
Nothing is ever deleted; a changed answer is a new line. A person's and an AI's answers are kept apart ("by"), so the two can be
compared before either is trusted. Connector tools: label_tasks, label_next (the picture as an image plus the question),
label_answer (by "ai:<model>").
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

PICTURES = {".jpg", ".jpeg", ".png", ".webp"}


def _read(task: Path) -> dict:
    return json.loads((Path(task) / "task.json").read_text(encoding="utf-8"))


def new(
    task,
    images,
    question,
    labels,
    instructions="",
    example=None,
    example_label="",
    example_why="",
    most=0,
    seed=1,
    ai_may_look=False,
) -> dict:
    """``ai_may_look``: an online AI that labels gets the pictures, so they leave this machine. Off unless the owner of the pictures says yes."""
    task, images = Path(task), Path(images)
    if (task / "task.json").exists():
        raise SystemExit(f"{task} has a task already; nothing changed")
    items = sorted(
        str(p.resolve()) for p in images.rglob("*") if p.suffix.lower() in PICTURES
    )
    if example:
        items = [p for p in items if Path(p).resolve() != Path(example).resolve()]
    random.Random(seed).shuffle(items)
    if most:
        items = items[:most]
    if not items:
        raise SystemExit(f"no pictures in {images}")
    keys = []
    for spec in labels:
        key, name, hint = (spec.split("|") + ["", ""])[:3]
        keys.append({"key": key, "name": name or key, "hint": hint})
    task.mkdir(parents=True, exist_ok=True)
    t = {"question": question, "labels": keys, "instructions": instructions, "items": items,
         "example": {"image": str(Path(example).resolve()), "label": example_label, "why": example_why} if example else None,
         "ai_may_look": bool(ai_may_look),
         "made": time.strftime("%Y-%m-%dT%H:%M:%S")}  # fmt: skip
    (task / "task.json").write_text(
        json.dumps(t, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    return {"task": str(task), "items": len(items), "labels": [k["key"] for k in keys]}


def answers(task) -> list:
    f = Path(task) / "answers.jsonl"
    return (
        [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        if f.exists()
        else []
    )


def latest(task, by_prefix: str) -> dict:
    """item -> label, the last answer of labellers whose name starts with ``by_prefix`` ("human", "ai")."""
    out = {}
    for a in answers(task):
        if a["by"].startswith(by_prefix):
            out[a["item"]] = a["label"]
    return out


def next_item(task, by: str):
    """The first picture this labeller has not answered yet, as (index, path), or None when all are done."""
    t, done = _read(task), latest(task, by.split(":")[0])
    for i, p in enumerate(t["items"]):
        if p not in done:
            return i, p
    return None


def answer(task, item: str, label: str, by: str) -> dict:
    t = _read(task)
    if label not in {k["key"] for k in t["labels"]}:
        raise ValueError(f"label must be one of {[k['key'] for k in t['labels']]}")
    if item not in t["items"]:
        raise ValueError("not a picture of this task")
    if not (by == "human" or by.startswith("ai")):
        raise ValueError('by: "human" or "ai:<model>"')
    with (Path(task) / "answers.jsonl").open("a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {
                    "item": item,
                    "label": label,
                    "by": by,
                    "t": time.strftime("%Y-%m-%dT%H:%M:%S"),
                }
            )
            + "\n"
        )
    return show(task)


def show(task) -> dict:
    t = _read(task)
    out = {"task": str(task), "question": t["question"], "items": len(t["items"])}
    for who in ("human", "ai"):
        got = latest(task, who)
        counts = {}
        for v in got.values():
            counts[v] = counts.get(v, 0) + 1
        out[who] = {"done": len(got), "counts": counts}
    h, a = latest(task, "human"), latest(task, "ai")
    both = [k for k in h if k in a]
    out["human_vs_ai"] = {"both": len(both), "same": sum(h[k] == a[k] for k in both)}
    return out


def tasks(root) -> list:
    root = Path(root)
    return [{"task": str(p.parent), **{k: v for k, v in show(p.parent).items() if k != "task"}} for p in sorted(root.glob("*/task.json"))] if root.exists() else []  # fmt: skip


PAGE = """<!doctype html><html><head><meta charset=utf-8><title>Labeler</title><style>
body{font-family:system-ui;margin:12px;background:#111;color:#eee;text-align:center}
img{max-width:96vw;max-height:62vh;border-radius:8px}
.b{font-size:26px;padding:14px 30px;margin:8px;border-radius:10px;border:0;cursor:pointer;color:#fff;background:#456}
.b small{display:block;font-size:15px;opacity:.85}#start{background:#26c}#back{font-size:16px;padding:6px 14px}
.box{max-width:900px;margin:auto;text-align:left;font-size:19px;line-height:1.45}#top{font-size:20px;margin:6px}
</style></head><body><div id=app></div><script>
const T=%(task)s; let i=%(start)d, hist=[];
const colours=['#2a7','#c33','#666','#a6a','#c80','#38c'];
function buttons(){return T.labels.map((l,n)=>'<button class=b style="background:'+colours[n%%6]+'" onclick="send(\\''+l.key+'\\')">'+l.name+'<small>'+(l.hint||'')+'</small></button>').join('')}
function intro(){let ex='';if(T.example){const l=T.labels.find(x=>x.key==T.example.label)||{name:T.example.label};
 ex='<h3>Example</h3><img src="/example"><p>Answer here: <b>'+l.name+'</b>. '+(T.example.why||'')+'</p>'}
 document.getElementById('app').innerHTML='<div class=box><h2>How it works</h2><p><b>The question for every picture:</b> '+T.question+'</p>'+
 (T.instructions?'<p>'+T.instructions+'</p>':'')+'<p><b>The answers:</b></p><ul>'+T.labels.map(l=>'<li><b>'+l.name+'</b>: '+(l.hint||'')+'</li>').join('')+
 '</ul><p>You see one picture at a time. Click an answer and the next picture comes. "back" changes the last one. You can stop any time: every answer is saved at once. Keys: the first letter of each answer.</p>'+ex+
 '</div><button class=b id=start onclick="pic()">Start ('+(T.items.length-i)+' pictures left)</button>'}
function pic(){if(i>=T.items.length){document.getElementById('app').innerHTML='<h2>All pictures are labelled. Thank you!</h2>';return}
 document.getElementById('app').innerHTML='<div id=top>Picture <b>'+(i+1)+'</b> of '+T.items.length+' &nbsp;|&nbsp; '+T.question+'</div><img src="/item/'+i+'"><div>'+buttons()+'</div><button class=b id=back onclick="back()">back</button>'}
async function send(k){const r=await fetch('/answer',{method:'POST',body:JSON.stringify({i:i,label:k})});const j=await r.json();
 if(!j.ok){alert('Not saved: '+j.why);return} hist.push(i); i=j.next; pic()}
function back(){if(hist.length){i=hist.pop();pic()}}
document.addEventListener('keydown',e=>{if(!document.getElementById('top'))return;const l=T.labels.find(x=>x.key.toLowerCase()==e.key.toLowerCase()||x.name[0].toLowerCase()==e.key.toLowerCase());if(l)send(l.key);if(e.key=='Backspace')back()});
intro();
</script></body></html>"""


def serve(task, port=8767) -> None:
    from http.server import BaseHTTPRequestHandler, HTTPServer

    task = Path(task)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def _send(self, code, body, kind):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            t = _read(task)
            if self.path.startswith("/item/"):
                p = Path(t["items"][int(self.path.split("/")[2])])
                return self._send(
                    200,
                    p.read_bytes(),
                    "image/png" if p.suffix.lower() == ".png" else "image/jpeg",
                )
            if self.path.startswith("/example") and t.get("example"):
                p = Path(t["example"]["image"])
                return self._send(
                    200,
                    p.read_bytes(),
                    "image/png" if p.suffix.lower() == ".png" else "image/jpeg",
                )
            n = next_item(task, "human")
            public = {
                k: t[k] for k in ("question", "labels", "instructions", "example")
            } | {"items": [None] * len(t["items"])}
            html = PAGE % {
                "task": json.dumps(public, ensure_ascii=False),
                "start": n[0] if n else len(t["items"]),
            }
            self._send(200, html.encode(), "text/html; charset=utf-8")

        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            try:
                t = _read(task)
                answer(task, t["items"][int(d["i"])], d["label"], "human")
                n = next_item(task, "human")
                out = {"ok": True, "next": n[0] if n else len(t["items"])}
            except (ValueError, IndexError, KeyError) as e:
                out = {"ok": False, "why": str(e)}
            self._send(200, json.dumps(out).encode(), "application/json")

    print(f"http://127.0.0.1:{port}/", flush=True)
    HTTPServer(("127.0.0.1", port), H).serve_forever()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    n = sub.add_parser("new")
    n.add_argument("--task", required=True)
    n.add_argument("--images", required=True)
    n.add_argument("--question", required=True)
    n.add_argument(
        "--label", action="append", required=True, help='"key|name|hint", repeat'
    )
    n.add_argument("--instructions", default="")
    n.add_argument("--example")
    n.add_argument("--example-label", default="")
    n.add_argument("--example-why", default="")
    n.add_argument("--most", type=int, default=0)
    n.add_argument("--ai-may-look", action="store_true", help="an AI may label too: an online AI gets the pictures, they leave this machine")  # fmt: skip
    for name in ("serve", "show", "export"):
        p = sub.add_parser(name)
        p.add_argument("--task", required=True)
        p.add_argument("--port", type=int, default=8767)
        p.add_argument("--by", default="human")
    a = ap.parse_args(argv)
    if a.what == "new":
        print(json.dumps(new(a.task, a.images, a.question, a.label, a.instructions, a.example, a.example_label, a.example_why, a.most, ai_may_look=a.ai_may_look)))  # fmt: skip
    elif a.what == "serve":
        serve(a.task, a.port)
    elif a.what == "show":
        print(json.dumps(show(a.task), indent=1, ensure_ascii=False))
    else:
        for item, label in latest(a.task, a.by).items():
            print(f"{item},{label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
