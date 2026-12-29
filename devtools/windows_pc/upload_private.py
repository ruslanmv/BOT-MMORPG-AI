"""Copy the PC's own run material to a PRIVATE Hugging Face dataset, so local copies can be deleted later (the owner, 2026-12-28:
"upload all things in Hugging Face as a dataset for future usage, so later we can delete the videos that are not needed").

    .venv\\Scripts\\python devtools\\windows_pc\\hf_ipv4.py devtools\\windows_pc\\upload_private.py --repo ruslanmv/bot-mmorpg-ai-genshin-private \\
        --stage E:\\botmmo-upload-stage videos_f=F:\\botmmo-recordings\\genshin-videos videos_e=E:\\botmmo-private-videos\\genshin ...

The dataset is created PRIVATE and stays so: Genshin material is "restricted" in devtools/next_games/rights.py (nothing public), and the
pictures show the player's UID. Each NAME=FOLDER becomes a top-level folder of the dataset through a link in --stage (nothing is copied
on the PC). huggingface_hub's upload_large_folder resumes where it stopped (its notes stay in --stage). Nothing is deleted anywhere.
"""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path


def link(stage: Path, name: str, target: Path) -> None:
    p = stage / name
    if p.exists():
        return
    if (
        os.name == "nt"
    ):  # a junction needs no administrator; the upload walks it like a folder
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(p), str(target)],
            check=True,
            capture_output=True,
        )
    else:
        p.symlink_to(target, target_is_directory=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--stage", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("parts", nargs="+", help="NAME=FOLDER")
    a = ap.parse_args(argv)
    from huggingface_hub import HfApi

    api = HfApi()
    api.create_repo(a.repo, repo_type="dataset", private=True, exist_ok=True)
    if not api.repo_info(a.repo, repo_type="dataset").private:
        raise SystemExit(f"{a.repo} is not private: nothing uploaded")
    a.stage.mkdir(parents=True, exist_ok=True)
    for part in a.parts:
        name, folder = part.split("=", 1)
        link(a.stage, name, Path(folder))
    api.upload_large_folder(
        repo_id=a.repo,
        folder_path=str(a.stage),
        repo_type="dataset",
        num_workers=a.workers,
    )
    print("done", a.repo, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
