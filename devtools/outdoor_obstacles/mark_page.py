"""A local page for the eyes check: one sheet at a time, three buttons under each picture, saved through looked_at.py mark (the owner
asked for it on 2026-12-28: "a page where I click the result is simpler"). Nothing leaves the PC; the eyes' answers are never shown.

    python devtools/outdoor_obstacles/mark_page.py --out .dev-data/eyes_check [--port 8766]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = """<!doctype html><html><head><meta charset=utf-8><title>Eyes check</title><style>
body{font-family:system-ui;margin:12px;background:#111;color:#eee}img{width:100%%;max-width:1300px;display:block}
.row{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;max-width:1300px;margin-top:8px}
.pic{background:#222;padding:8px;border-radius:8px}.pic b{font-size:20px;margin-right:8px}
button{font-size:18px;padding:8px 16px;margin:2px;border-radius:6px;border:1px solid #555;background:#333;color:#eee;cursor:pointer}
button.on{background:#2a7;color:#fff}#save{background:#26c;font-size:20px;margin-top:10px}#msg{margin:8px 0;font-size:18px}
</style></head><body>
<h2>Eyes check: page <span id=p></span> of %(pages)d &nbsp; <small>(done: <span id=done></span>)</small></h2>
<p>Each picture: she walks <b>2 seconds straight towards the yellow arrow</b>. <b>Open</b> = she just walks. <b>Closed</b> = she would stop, climb, fall or swim. <b>?</b> = cannot say.
Keys: 1-6 choose the picture, o / c / ? answer, Enter saves.</p>
<img id=img><div class=row id=row></div><button id=save>Save this page and go on</button><div id=msg></div>
<script>
const pages=%(pages)d, per=%(per)d; let done=%(done)s; let page=1; while(done.includes(page)&&page<pages)page++;
let ans=[], cur=0;
function draw(){document.getElementById('p').textContent=page;document.getElementById('done').textContent=done.length+' of '+pages;
 document.getElementById('img').src='/page/'+page+'?'+Date.now(); ans=Array(per).fill(''); cur=0;
 const r=document.getElementById('row'); r.innerHTML='';
 for(let i=0;i<per;i++){const d=document.createElement('div');d.className='pic';d.innerHTML='<b>'+(i+1)+'</b>';
  [['o','Open'],['c','Closed'],['?','?']].forEach(([k,t])=>{const b=document.createElement('button');b.textContent=t;b.onclick=()=>{ans[i]=k;cur=Math.min(i+1,per-1);paint()};b.dataset.i=i;b.dataset.k=k;d.appendChild(b)});r.appendChild(d)} paint()}
function paint(){document.querySelectorAll('.pic button').forEach(b=>b.classList.toggle('on',ans[b.dataset.i]==b.dataset.k))}
document.getElementById('save').onclick=async()=>{if(ans.includes('')){msg('Answer all '+per+' pictures first.');return}
 const r=await fetch('/mark',{method:'POST',body:JSON.stringify({page:page,answers:ans.join('')})});const j=await r.json();
 if(!j.ok){msg('Not saved: '+j.why);return} done=j.done; msg('Page '+page+' saved.');
 if(done.length>=pages){document.body.innerHTML='<h2>All '+pages+' pages are marked. Thank you! Tell Claude it is done.</h2>';return}
 do{page=page%%pages+1}while(done.includes(page)); draw()};
function msg(t){document.getElementById('msg').textContent=t}
document.addEventListener('keydown',e=>{if(e.key>='1'&&e.key<=String(per)){cur=+e.key-1}else if(e.key=='o'||e.key=='c'||e.key=='?'){ans[cur]=e.key;cur=Math.min(cur+1,per-1);paint()}else if(e.key=='Enter'){document.getElementById('save').click()}});
draw();
</script></body></html>"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--port", type=int, default=8766)
    a = ap.parse_args(argv)
    sheets = sorted(a.out.glob("page_*.jpg"))
    marks = a.out / "page_marks.json"

    def done():
        return (
            sorted(json.loads(marks.read_text()).keys(), key=int)
            if marks.exists()
            else []
        )

    class H(BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def _send(self, code, body, kind):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/page/"):
                n = int(self.path.split("/")[2].split("?")[0])
                return self._send(200, sheets[n - 1].read_bytes(), "image/jpeg")
            html = PAGE % {
                "pages": len(sheets),
                "per": 6,
                "done": json.dumps([int(x) for x in done()]),
            }
            self._send(200, html.encode(), "text/html; charset=utf-8")

        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            r = subprocess.run([sys.executable, str(HERE / "looked_at.py"), "mark", "--out", str(a.out), "--page", str(int(d["page"])), d["answers"]], capture_output=True, text=True)  # fmt: skip
            if r.returncode == 0:
                got = json.loads(marks.read_text()) if marks.exists() else {}
                got[str(int(d["page"]))] = d["answers"]
                marks.write_text(json.dumps(got))
            out = {
                "ok": r.returncode == 0,
                "why": (r.stderr or r.stdout)[-300:],
                "done": [int(x) for x in done()],
            }
            self._send(200, json.dumps(out).encode(), "application/json")

    print(f"http://127.0.0.1:{a.port}/  ({len(sheets)} pages)", flush=True)
    HTTPServer(("127.0.0.1", a.port), H).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
