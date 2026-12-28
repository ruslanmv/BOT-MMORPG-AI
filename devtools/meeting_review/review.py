"""Judge the saved meetings with enemies: one page on this computer, a few buttons (README.md).

    python devtools/meeting_review/review.py                    # opens http://127.0.0.1:... in the browser
    python devtools/meeting_review/review.py --status           # how far it is, in numbers

You say what you see BEFORE the page tells what the AI wanted to do, so its answer can't influence yours. Nothing leaves this computer.
"""

from __future__ import annotations

import argparse
import html
import json
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DEV = Path(__file__).resolve().parents[2] / ".dev-data"
SEE = {
    "single_small": "One small enemy",
    "strong_or_group": "A strong enemy, or more than one",
    "none": "No enemy at all",
    "unclear": "I can't tell",
}
COUNTED = ("single_small", "strong_or_group")
NEEDED, PROPOSED, MOST_NOTHING = 50, 10, 2  # as in survival/live.py


class Reviews:
    """``counted``: the file that survival/live.py reads. ``other``: no enemy, or unclear; they never count."""

    def __init__(self, meetings, counted=DEV / "enemy_eyes" / "meeting_reviews.jsonl", other=None):  # fmt: skip
        self.meetings, self.counted = Path(meetings), Path(counted)
        self.other = Path(other) if other else self.counted.with_name("meeting_reviews_other.jsonl")  # fmt: skip

    @staticmethod
    def _rows(f: Path) -> list:
        if not f.exists():
            return []
        return [json.loads(x) for x in f.read_text(encoding="utf-8-sig").splitlines() if x.strip()]  # fmt: skip

    def done(self) -> list:
        return self._rows(self.counted) + self._rows(self.other)

    def _meeting(self, name):
        # Match Keeper's IDs. A thumbnail request need only read one meeting.
        if not name or not all(c.isalnum() or c in "-_" for c in name):
            return None
        folder = self.meetings / name
        f = folder / "meeting.json"
        if not f.is_file() or not f.resolve().is_relative_to(self.meetings.resolve()):
            return None
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None
        if (
            isinstance(m, dict)
            and m.get("meeting") == name
            and m.get("only_watching") is True
            and isinstance(m.get("would_fight"), bool)
            and isinstance(m.get("pictures"), list)
            and 1 <= len(m["pictures"]) <= 5
            and all(
                (folder / f"{n}.jpg").is_file()
                for n in range(1, len(m["pictures"]) + 1)
            )
        ):
            return m
        return None

    def all(self) -> dict:
        out = {}
        for f in sorted(self.meetings.glob("*/meeting.json")):
            m = self._meeting(f.parent.name)
            if m:
                out[m["meeting"]] = m
        return out

    def left(self) -> list:
        seen = {r["meeting"] for r in self.done()}
        return [m for k, m in self.all().items() if k not in seen]

    def save(self, meeting: str, enemy: str, by: str) -> dict:
        m = self._meeting(meeting)
        if m is None or enemy not in SEE or meeting in {r["meeting"] for r in self.done()}:  # fmt: skip
            raise ValueError("unknown meeting or answer, or judged already")
        row = {"meeting": meeting, "only_watching": True, "would_fight": bool(m["would_fight"]), "enemy": enemy, "by": by}  # fmt: skip
        f = self.counted if enemy in COUNTED else self.other
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as h:
            h.write(json.dumps(row) + "\n")
        return row

    def undo(self) -> str:
        """Takes the newest answer back, for a wrong click."""
        files = [f for f in (self.counted, self.other) if self._rows(f)]
        if not files:
            return ""
        f = max(files, key=lambda x: x.stat().st_mtime_ns)
        rows = self._rows(f)
        f.write_text("".join(json.dumps(r) + "\n" for r in rows[:-1]), encoding="utf-8")
        return rows[-1]["meeting"]

    def status(self, left=None) -> dict:
        c, o = self._rows(self.counted), self._rows(self.other)
        risky = [r["meeting"] for r in c if r["would_fight"] and r["enemy"] != "single_small"]  # fmt: skip
        fights = sum(r["would_fight"] for r in c)
        air = sum(r["would_fight"] and r["enemy"] == "none" for r in o)
        return {"judged": len(c), "needed": NEEDED, "wanted_to_fight": fights, "fights_needed": PROPOSED, "risky": risky,
                "wanted_to_fight_nothing": air, "not_counted": len(o), "left": len(self.left() if left is None else left),
                "enough": len(c) >= NEEDED and fights >= PROPOSED and not risky and air <= MOST_NOTHING}  # fmt: skip

    def render(self, key, last):
        return page(self, key, last)

    def picture(self, m, n):
        meta = self._meeting(m)
        if meta and n in ("1", "2", "3", "4", "5") and int(n) <= len(meta["pictures"]):
            path = self.meetings / m / f"{n}.jpg"
            if path.is_file() and path.resolve().is_relative_to(
                self.meetings.resolve()
            ):
                return path.read_bytes(), "image/jpeg"
        return None

    def answer(self, form, by):
        row = self.save(form.get("m", [""])[0], form.get("enemy", [""])[0], by)
        choice = "wanted to fight" if row["would_fight"] else "did not want to fight"
        return f"You said: {SEE[row['enemy']].lower()}. The AI {choice}."


# A held key must not answer the next card. Let the reviewer see the image first.
SHORTCUTS = """<script>
let sent = false;
document.addEventListener('submit', event => {
  if (sent) event.preventDefault();
  sent = true;
});
document.addEventListener('keydown', event => {
  if (event.repeat || event.ctrlKey || event.metaKey || event.altKey || sent) return;
  if (!/^[1-4]$/.test(event.key)) return;
  const image = document.querySelector('main img');
  if (image && image.complete && image.naturalWidth)
    document.querySelectorAll('button[name]')[Number(event.key)-1]?.click();
});
</script>"""

CSS = """body{font:18px system-ui;margin:0;background:#111827;color:#f8fafc}main{max-width:1000px;margin:auto;padding:16px}
img{width:100%;border-radius:12px}#s{display:flex;gap:8px;margin:8px 0}#s img{width:19%;cursor:pointer;border-radius:6px}
button{font:inherit;padding:14px 18px;min-height:48px;border:0;border-radius:12px;background:#2563eb;color:#fff;cursor:pointer;margin:0 8px 8px 0}
button.q{background:#334155}p{color:#cbd5e1}.w{color:#fca5a5}"""


def page(r: Reviews, key: str, last: str = "") -> str:
    left = r.left()
    s = r.status(left)
    e = html.escape
    head = f"<p>{s['judged']} of {NEEDED} judged, {s['wanted_to_fight']} of {PROPOSED} with a planned fight. {s['left']} waiting.</p>"  # fmt: skip
    if s["risky"]:
        head += f"<p class=w>Fighting stays off: it wanted to fight a strong enemy or a group {len(s['risky'])} time(s).</p>"  # fmt: skip
    undo = f"<form method=post action='/undo?k={key}'><button class=q>Undo my last answer</button></form>" if r.done() else ""  # fmt: skip
    if not left:
        body = "<h1>Nothing left to judge</h1>"
    else:
        m = left[0]
        pics = [f"/pic?k={key}&m={e(m['meeting'])}&n={i}" for i in range(1, len(m["pictures"]) + 1)]  # fmt: skip
        big = pics[min(1, len(pics) - 1)] if pics else ""
        small = "".join(f"<img src='{p}' alt='picture {i}' onclick=\"b.src=this.src\">" for i, p in enumerate(pics, 1))  # fmt: skip
        keys = "".join(f"<button name=enemy value={k}{' class=q' if k not in COUNTED else ''}>{i} · {v}</button>" for i, (k, v) in enumerate(SEE.items(), 1))  # fmt: skip
        body = f"<h1>What do you see?</h1><img id=b src='{big}' alt='the meeting'><div id=s>{small}</div><form method=post action='/say?k={key}'><input type=hidden name=m value='{e(m['meeting'])}'>{keys}</form>"  # fmt: skip
    return f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Meetings</title><style>{CSS}</style><main>{f'<p>{e(last)}</p>' if last else ''}{body}{head}{undo}</main>{SHORTCUTS}"  # fmt: skip


def server(r, by: str, port: int = 0):
    key = secrets.token_urlsafe(16)

    class H(BaseHTTPRequestHandler):
        last = ""

        def _send(self, code, data: bytes, kind="text/html; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def _ok(self) -> dict:
            """Only this computer, only the page that was opened here."""
            q = parse_qs(urlparse(self.path).query)
            host = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != host or not secrets.compare_digest(q.get("k", [""])[0].encode(), key.encode()):  # fmt: skip
                self._send(403, b"no")
                return {}
            return q

        def do_GET(self):
            q = self._ok()
            if not q:
                return
            if urlparse(self.path).path == "/pic":
                m, n = q.get("m", [""])[0], q.get("n", [""])[0]
                picture = r.picture(m, n)
                if picture:
                    return self._send(200, *picture)
                return self._send(404, b"")
            self._send(200, r.render(key, H.last).encode())

        def do_POST(self):
            if not self._ok():
                return
            size = min(int(self.headers.get("Content-Length") or 0), 4096)
            form = parse_qs(self.rfile.read(size).decode("utf-8", "replace"))
            try:
                if urlparse(self.path).path == "/undo":
                    H.last = "Taken back." if r.undo() else ""
                else:
                    H.last = r.answer(form, by)
            except ValueError as err:
                H.last = str(err)
            self.send_response(303)
            self.send_header("Location", f"/?k={key}")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", port), H)
    return s, f"http://127.0.0.1:{s.server_port}/?k={key}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--meetings", default=str(DEV / "meetings"))
    ap.add_argument("--by", default="owner", help="who judges: owner or pc")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    r = Reviews(a.meetings)
    if a.status:
        return print(json.dumps(r.status(), indent=1))
    serve(r, a.by, a.port)


def serve(r, by: str, port: int = 0):
    s, url = server(r, by, port)
    print(f"Open {url}   (Ctrl+C ends it)", flush=True)
    webbrowser.open(url)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        s.server_close()


if __name__ == "__main__":
    main()
