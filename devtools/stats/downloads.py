"""How often are the app and our AIs downloaded? GitHub and Hugging Face count; this keeps one line a day.

    python devtools/stats/downloads.py save              # once a day; a second call the same day changes nothing
    python devtools/stats/downloads.py report [days]     # what is new in the last 7 days
    python devtools/stats/downloads.py mark REPO ...     # give AI pages the small file Hugging Face counts

The daily lines stay private (owner, 2027-01-02): dataset ruslanmv/bot-mmorpg-ai-backups, stats/downloads.jsonl.
Numbers count downloads, not people. Nothing here knows who downloaded. Guide: docs/download-counts.md
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request

GITHUB = "https://api.github.com/repos/ruslanmv/BOT-MMORPG-AI"
HUB = "https://huggingface.co/api"
REPO, FILE = "ruslanmv/bot-mmorpg-ai-backups", "stats/downloads.jsonl"
MARK = "config.json"


def ask(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "BOT-MMORPG-AI-stats/1"})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 -- fixed https hosts
        return json.load(r)


def now_line(get=ask) -> dict:
    """The running totals at this moment."""
    app, page = {}, 1
    while True:
        some = get(f"{GITHUB}/releases?per_page=100&page={page}")
        for r in some:
            n = sum(a["download_count"] for a in r["assets"] if a["name"].endswith(".exe"))
            if n:
                app[r["tag_name"]] = n
        if len(some) < 100:
            break
        page += 1
    ais = get(f"{HUB}/models?author=ruslanmv&search=autoteach&limit=1000&expand[]=downloadsAllTime&expand[]=private")
    videos = get(f"{HUB}/datasets/ruslanmv/bot-mmorpg-ai-videos?expand[]=downloadsAllTime")
    return {
        "day": time.strftime("%Y-%m-%d", time.gmtime()),
        "app": app,
        "ai": {m["id"].split("/")[1]: m.get("downloadsAllTime", 0) for m in ais if not m.get("private")},
        "videos": videos.get("downloadsAllTime", 0),
    }


def add(lines: list, new: dict) -> bool:
    """One line a day."""
    if any(x["day"] == new["day"] for x in lines):
        return False
    lines.append(new)
    return True


def report(lines: list, days: int = 7) -> str:
    if not lines:
        return "No numbers saved yet."
    last = lines[-1]
    start = time.strftime("%Y-%m-%d", time.gmtime(time.mktime(time.strptime(last["day"], "%Y-%m-%d")) - days * 86400))
    first = ([x for x in lines if x["day"] <= start] or lines[:1])[-1]
    new = lambda k: sorted(((n - first[k].get(i, 0), i) for i, n in last[k].items()), reverse=True)  # noqa: E731
    app, ai = new("app"), new("ai")
    out = [
        f"{first['day']} to {last['day']}",
        f"App: {sum(last['app'].values())} downloads in all, {sum(n for n, _ in app)} new",
        *[f"  {i}: {n} new" for n, i in app if n > 0],
        f"AIs: {sum(last['ai'].values())} downloads in all, {sum(n for n, _ in ai)} new",
        *[f"  {i}: {n} new" for n, i in ai[:5] if n > 0],
    ]
    return "\n".join(out)


def mark_file(repo_id: str) -> bytes:
    """No "model_type" or "architectures": with those, Hugging Face would take it for a transformers model."""
    about = {
        "format": "bot-mmorpg-ai",
        "name": repo_id.split("/")[1],
        "app": "https://github.com/ruslanmv/BOT-MMORPG-AI",
        "about": "This small file only lets Hugging Face count downloads. The AI itself is in the other files.",
    }
    return (json.dumps(about, indent=2) + "\n").encode()


def mark(api, repos) -> None:
    for repo_id in repos:
        info = api.model_info(repo_id)
        have = {s.rfilename for s in info.siblings}
        if info.private or MARK in have:
            print("skipped", repo_id)
            continue
        api.upload_file(path_or_fileobj=mark_file(repo_id), path_in_repo=MARK, repo_id=repo_id, commit_message="Small file so that downloads are counted")  # fmt: skip
        after = {s.rfilename for s in api.model_info(repo_id).siblings}
        assert after == have | {MARK}, (repo_id, after ^ have)
        print("done", repo_id, flush=True)


def _read(api) -> list:
    from huggingface_hub import hf_hub_download

    if not api.file_exists(REPO, FILE, repo_type="dataset"):
        return []
    with open(hf_hub_download(REPO, FILE, repo_type="dataset"), encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def main(argv) -> None:
    from huggingface_hub import HfApi

    api, what = HfApi(), (argv or ["report"])[0]
    if what == "mark":
        return mark(api, argv[1:])
    lines = _read(api)
    if what == "save":
        if add(lines, now_line()):
            if not api.dataset_info(REPO).private:
                raise SystemExit("the place for the numbers is not private")
            body = "".join(json.dumps(x) + "\n" for x in lines).encode()
            api.upload_file(path_or_fileobj=body, path_in_repo=FILE, repo_id=REPO, repo_type="dataset", commit_message="Download counts")  # fmt: skip
            print("saved", lines[-1]["day"])
        else:
            print("already saved today")
    print(report(lines, int(argv[1]) if len(argv) > 1 else 7))


if __name__ == "__main__":
    main(sys.argv[1:])
