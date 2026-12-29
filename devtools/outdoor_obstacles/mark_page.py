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
body{font-family:system-ui;margin:10px;background:#111;color:#eee;text-align:center}
img{max-width:96vw;max-height:70vh;border-radius:8px}
button{font-size:28px;padding:14px 34px;margin:8px;border-radius:10px;border:0;cursor:pointer;color:#fff}
#o{background:#2a7}#c{background:#c33}#q{background:#666}#back{background:#444;font-size:18px;padding:8px 16px}
#top{font-size:20px;margin:4px}#msg{font-size:18px;min-height:24px}
</style></head><body>
<div id=top>Picture <b id=n></b> of %(total)d &nbsp;|&nbsp; she walks <b>2 seconds straight towards the yellow arrow</b></div>
<img id=img><div>
<button id=o>Open<br><small>she just walks</small></button>
<button id=c>Closed<br><small>stop, climb, fall, swim</small></button>
<button id=q>?<br><small>cannot say</small></button></div>
<button id=back>back one picture</button><div id=msg></div>
<script>
const pages=%(pages)d, counts=%(counts)s; let done=%(done)s; const per=()=>counts[page-1];
let page=1; while(done.includes(page)&&page<pages)page++;
let i=0, ans=[];
function show(){document.getElementById('n').textContent=(counts.slice(0,page-1).reduce((a,b)=>a+b,0)+i+1);
 document.getElementById('img').src='/pic/'+page+'/'+(i+1)}
async function answer(k){ans[i]=k; if(i<per()-1){i++;show();return}
 const r=await fetch('/mark',{method:'POST',body:JSON.stringify({page:page,answers:ans.join('')})});const j=await r.json();
 if(!j.ok){msg('Not saved: '+j.why);return} done=j.done; msg('Page '+page+' saved.');
 if(done.length>=pages){document.body.innerHTML='<h2>All '+counts.reduce((a,b)=>a+b,0)+' pictures are marked. Thank you! Tell Claude it is done.</h2>';return}
 do{page=page%%pages+1}while(done.includes(page)); i=0; ans=[]; show()}
function msg(t){document.getElementById('msg').textContent=t}
document.getElementById('o').onclick=()=>answer('o');document.getElementById('c').onclick=()=>answer('c');document.getElementById('q').onclick=()=>answer('?');
document.getElementById('back').onclick=()=>{if(i>0){i--;show()}};
document.addEventListener('keydown',e=>{if(e.key=='o')answer('o');else if(e.key=='c')answer('c');else if(e.key=='?')answer('?');else if(e.key=='Backspace'&&i>0){i--;show()}});
show();
</script></body></html>"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--port", type=int, default=8766)
    a = ap.parse_args(argv)
    sheets = sorted(a.out.glob("page_*.jpg"))

    def pictures_on(
        sheet,
    ) -> int:  # the last page can have fewer than six; an empty cell is black
        import cv2

        im = cv2.imread(str(sheet))
        return sum(
            im[3 + r * 366 : 363 + r * 366, 3 + c * 646 : 643 + c * 646].mean() > 3
            for r in range(3)
            for c in range(2)
        )

    counts = [int(pictures_on(x)) for x in sheets]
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
            if self.path.startswith("/pic/"):
                import cv2

                _, _, pg, k = self.path.split("?")[0].split("/")
                im = cv2.imread(str(sheets[int(pg) - 1]))
                r, c = divmod(int(k) - 1, 2)
                cell = im[3 + r * 366 : 363 + r * 366, 3 + c * 646 : 643 + c * 646]
                ok, jpg = cv2.imencode(
                    ".jpg",
                    cv2.resize(
                        cell, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC
                    ),
                )
                return self._send(200, jpg.tobytes(), "image/jpeg")
            if self.path.startswith("/page/"):
                n = int(self.path.split("/")[2].split("?")[0])
                return self._send(200, sheets[n - 1].read_bytes(), "image/jpeg")
            html = PAGE % {
                "pages": len(sheets),
                "counts": json.dumps(counts),
                "total": sum(counts),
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
