"""Build Mission Control (dev dashboard) from registry.json: python3 devtools/next_games/mission.py

Read-only monitoring page; every number and status comes from registry.json (evidence-derived).
Images: our own captures first, then external research references (internal page only), else a
"Gameplay preview coming soon" placeholder.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def image_list(g: dict) -> list[dict]:
    out = []
    for s in g["media"]["screenshots"]:
        if not s.get("ok"):
            continue
        if s["kind"] == "own":
            p = s["path"]
            src = (
                p.replace("devtools/next_games/", "")
                if p.startswith("devtools/next_games/")
                else "../../" + p
            )
            card = (
                src.replace(".jpg", "_card.jpg")
                if src.startswith("media/")
                and (HERE / src.replace(".jpg", "_card.jpg")).exists()
                else src
            )
            out.append(
                {
                    "src": src,
                    "card": card,
                    "own": True,
                    "what": s.get("source", "our capture"),
                }
            )
        else:
            out.append(
                {
                    "src": s["url"],
                    "card": s["url"],
                    "own": False,
                    "what": "external reference (research only)",
                }
            )
    return out


def page(reg: dict) -> str:
    games = []
    for g in reg["games"]:
        games.append({**{k: g[k] for k in ("game_id", "title", "genre", "platform", "connects", "licence", "looks", "viral", "priority", "notes")},
                      "dev": g["development"], "eval": g["evaluation"], "media": {"status": g["media"]["status"],
                      "gameplay": g["media"]["gameplay"], "replays": g["media"]["replays"], "event_logs": g["media"]["event_logs"],
                      "tutorial": g["media"]["tutorial"]}, "release": g["release"], "model": g["model"], "rights": g["rights"], "images": image_list(g)})  # fmt: skip
    data = json.dumps({"built": reg["built"], "counters": reg["counters"], "history": reg["history"], "games": games},
                      ensure_ascii=False).replace("<", "\\u003c")  # fmt: skip
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer">
<title>Mission Control · BOT-MMORPG-AI</title><link rel="stylesheet" href="mission.css"></head>
<body><script id="data" type="application/json">{data}</script><script src="mission.js"></script></body></html>
"""


def main() -> None:
    reg = json.loads((HERE / "registry.json").read_text(encoding="utf-8"))
    (HERE / "mission.html").write_text(page(reg), encoding="utf-8")
    print("mission.html written")


if __name__ == "__main__":
    main()
