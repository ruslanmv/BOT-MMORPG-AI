"""Read and post notes in the shared handoff area (private HF dataset ruslanmv/bot-mmorpg-ai-handoff).

The sessions use it: "bot" = this BOT-MMORPG-AI session (models and bots), "studio" = the
AI Video Studio session (YouTube videos), "pc" = the Windows PC worker, "codex" = ChatGPT/Codex (questions for it go
through devtools/advisor/mailbox.py, one file each). messages.jsonl is append-only: one JSON object per line
{time, from, to, text}. Needs HF_TOKEN (the sandbox proxy injects the real token).

  python3 devtools/video_handoff/messages.py read [--last 10]
  python3 devtools/video_handoff/messages.py read --new bot        only what is unread for me
  python3 devtools/video_handoff/messages.py post "Xonotic passed its final test; see ready.json" [--to studio]

Live messages between running sessions can also go through the claude-code-remote send_message
tool (studio session id in docs/video-handoff/README.md); this file is the durable record.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

DATASET = "ruslanmv/bot-mmorpg-ai-handoff"
FILE = "messages.jsonl"
SEEN = Path(__file__).resolve().parents[2] / ".dev-data" / "messages_seen.json"


def _download(revision: str | None = None) -> list[dict]:
    from huggingface_hub import hf_hub_download
    from huggingface_hub.utils import EntryNotFoundError

    try:
        p = hf_hub_download(
            DATASET, FILE, repo_type="dataset", force_download=True, revision=revision
        )
    except EntryNotFoundError:  # not created yet
        return []
    # any other error must reach the caller: an empty list here once meant "start a new file" for post()
    return [
        json.loads(line)
        # one line in a Windows character set (15:11, 2026-12-28) must not close the channel for everybody
        for line in Path(p).read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]


def read(last: int = 10) -> list[dict]:
    return _download()[-last:]


def unread(me: str, msgs: list, seen_file: Path) -> list[dict]:
    """Only what others wrote to ``me`` since the last time this was asked on this computer (saves reading the same again)."""
    try:
        seen = int(json.loads(seen_file.read_text(encoding="utf-8"))[me])
    except (OSError, ValueError, KeyError, TypeError):
        seen = max(0, len(msgs) - 10)
    if seen > len(msgs):  # the channel could not be read or began again: nothing may be skipped
        seen = 0 if msgs else seen
    out = [m for m in msgs[seen:] if m.get("to") in (me, "all")]
    if msgs:
        try:
            old = json.loads(seen_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        seen_file.parent.mkdir(parents=True, exist_ok=True)
        seen_file.write_text(json.dumps(old | {me: len(msgs)}))
    return out


def post(text: str, sender: str = "bot", to: str = "studio") -> dict:
    from huggingface_hub import CommitOperationAdd, HfApi
    from huggingface_hub.utils import HfHubHTTPError

    api = HfApi()
    msg = {
        "time": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "from": sender,
        "to": to,
        "text": text,
    }
    for _ in range(5):
        # only on top of the file we have read: if another session posts in the same moment, read again
        head = api.dataset_info(DATASET).sha
        msgs = [*_download(head), msg]
        body = "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs)
        try:
            api.create_commit(
                DATASET,
                [CommitOperationAdd(path_in_repo=FILE, path_or_fileobj=body.encode())],
                commit_message=f"message from {sender}",
                repo_type="dataset",
                parent_commit=head,
            )
            return msg
        except HfHubHTTPError as e:
            if getattr(e.response, "status_code", 0) not in (409, 412):
                raise
    raise SystemExit("the channel is busy: nothing was posted, try again")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read")
    r.add_argument("--last", type=int, default=10)
    r.add_argument("--new", metavar="ME", help="only unread messages to bot, pc, studio or codex")
    p = sub.add_parser("post")
    p.add_argument("text")
    p.add_argument("--from", dest="sender", default="bot")
    p.add_argument("--to", default="studio")
    a = ap.parse_args()
    if a.cmd == "read":
        for m in unread(a.new, _download(), SEEN) if a.new else read(a.last):
            print(f"{m.get('time')} {m.get('from')} -> {m.get('to')}: {m.get('text')}")
    else:
        print(json.dumps(post(a.text, a.sender, a.to)))


if __name__ == "__main__":
    main()
