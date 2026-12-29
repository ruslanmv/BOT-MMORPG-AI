"""The shared research record of all sessions lives in a PRIVATE Hugging Face dataset, not in git (the owner, 2026-12-29: "logs are
only stored in Hugging Face; we don't want to contaminate the git project"). Dataset: ruslanmv/bot-mmorpg-ai-research.

    python devtools/windows_pc/hf_ipv4.py devtools/windows_pc/research_log.py read [summary|log|all]
    python devtools/windows_pc/hf_ipv4.py devtools/windows_pc/research_log.py add "2026-12-29 · PC · what → numbers → conclusion (code link)"
    python devtools/windows_pc/hf_ipv4.py devtools/windows_pc/research_log.py push LOCAL_FOLDER     # upload a folder's files as they are
    python devtools/windows_pc/hf_ipv4.py devtools/windows_pc/research_log.py get FILE OUT_FOLDER   # one file, e.g. autonomous-gaming/SUMMARY.md

Layout in the dataset: autonomous-gaming/SUMMARY.md (read first), LOG.md (one line per experiment, under ~100 lines), math/, physics/,
learning/, results/ (longer write-ups). Numbers only: no game pictures, no weights. HF_TOKEN from the environment.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = "ruslanmv/bot-mmorpg-ai-research"
BASE = "autonomous-gaming"


def api():
    from huggingface_hub import HfApi

    a = HfApi()
    a.create_repo(REPO, repo_type="dataset", private=True, exist_ok=True)
    if not a.repo_info(REPO, repo_type="dataset").private:
        raise SystemExit(f"{REPO} is not private: nothing done")
    return a


def fetch(a, name: str) -> str:
    from huggingface_hub import hf_hub_download

    try:
        return Path(
            hf_hub_download(REPO, f"{BASE}/{name}", repo_type="dataset")
        ).read_text(encoding="utf-8")
    except Exception:
        return ""


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    what = argv[0] if argv else "read"
    a = api()
    if what == "read":
        part = argv[1] if len(argv) > 1 else "summary"
        names = {
            "summary": ["SUMMARY.md"],
            "log": ["LOG.md"],
            "all": ["SUMMARY.md", "LOG.md"],
        }[part]
        for n in names:
            print(fetch(a, n))
    elif what == "add":
        line = " ".join(argv[1:]).strip()
        if not line:
            raise SystemExit(
                'add needs one line: "date · session · what → numbers → conclusion (link)"'
            )
        text = fetch(a, "LOG.md").rstrip("\n") + "\n- " + line.lstrip("- ") + "\n"
        a.upload_file(path_or_fileobj=text.encode("utf-8"), path_in_repo=f"{BASE}/LOG.md", repo_id=REPO, repo_type="dataset",
                      commit_message="log: " + line[:80])  # fmt: skip
        print("added")
    elif what == "push":
        a.upload_folder(
            repo_id=REPO,
            repo_type="dataset",
            folder_path=argv[1],
            commit_message="research record update",
        )
        print("pushed", argv[1])
    elif what == "get":
        out = Path(argv[2])
        out.mkdir(parents=True, exist_ok=True)
        (out / Path(argv[1]).name).write_text(
            fetch(a, argv[1].removeprefix(BASE + "/")), encoding="utf-8"
        )
        print("got", argv[1])
    else:
        raise SystemExit("read | add | push | get")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
