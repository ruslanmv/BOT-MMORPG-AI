"""Read and post notes in the shared handoff area (private HF dataset ruslanmv/bot-mmorpg-ai-handoff).

Both Claude sessions use it: "bot" = this BOT-MMORPG-AI session (models and bots), "studio" = the
AI Video Studio session (YouTube videos). messages.jsonl is append-only: one JSON object per line
{time, from, to, text}. Needs HF_TOKEN (the sandbox proxy injects the real token).

  python3 devtools/video_handoff/messages.py read [--last 10]
  python3 devtools/video_handoff/messages.py post "Xonotic passed its final test; see ready.json" [--to studio]

Live messages between running sessions can also go through the claude-code-remote send_message
tool (studio session id in docs/video-handoff/README.md); this file is the durable record.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import tempfile
from pathlib import Path

DATASET = "ruslanmv/bot-mmorpg-ai-handoff"
FILE = "messages.jsonl"


def _download() -> list[dict]:
    from huggingface_hub import hf_hub_download

    try:
        p = hf_hub_download(DATASET, FILE, repo_type="dataset", force_download=True)
    except Exception:  # noqa: BLE001  (file not created yet)
        return []
    return [
        json.loads(line)
        # one line in a Windows character set (15:11, 2026-12-28) must not close the channel for everybody
        for line in Path(p).read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]


def read(last: int = 10) -> list[dict]:
    return _download()[-last:]


def post(text: str, sender: str = "bot", to: str = "studio") -> dict:
    from huggingface_hub import HfApi

    msgs = _download()
    msg = {
        "time": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "from": sender,
        "to": to,
        "text": text,
    }
    msgs.append(msg)
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        f.write("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs))
    HfApi().upload_file(
        path_or_fileobj=f.name,
        path_in_repo=FILE,
        repo_id=DATASET,
        repo_type="dataset",
        commit_message=f"message from {sender}",
    )
    return msg


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read")
    r.add_argument("--last", type=int, default=10)
    p = sub.add_parser("post")
    p.add_argument("text")
    p.add_argument("--from", dest="sender", default="bot")
    p.add_argument("--to", default="studio")
    a = ap.parse_args()
    if a.cmd == "read":
        for m in read(a.last):
            print(f"{m.get('time')} {m.get('from')} -> {m.get('to')}: {m.get('text')}")
    else:
        print(json.dumps(post(a.text, a.sender, a.to)))


if __name__ == "__main__":
    main()
