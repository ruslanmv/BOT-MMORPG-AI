"""Upload the evidence videos to Hugging Face and link them from each model card (admin only).

Videos go to the dataset repo ``ruslanmv/bot-mmorpg-ai-videos`` (one MP4 per model,
30-60 s, recorded on data the model never trained on). With ``--cards``, each model's
README gets a short "Watch it work" line pointing to its video (added once; the model
weights are not touched, so the approved weights hash stays valid).

    HF_TOKEN=... .venv/bin/python devtools/sim_games/batch/upload_model_videos.py --cards
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
VIDEOS = REPO / ".dev-data" / "videos"
DATASET = "ruslanmv/bot-mmorpg-ai-videos"
# earlier clips kept in docs/videos, mapped to their models
EXISTING = {
    "autoteach-metadrive-traffic": "metadrive-demo.mp4",
    "autoteach-flare-screens": "flare-demo.mp4",
    "autoteach-flightgear-bank": "flightgear-demo.mp4",
    "autoteach-supertuxkart-karts": "supertuxkart-demo.mp4",
}
MARK = "<!-- evidence-video -->"


def seconds(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=False,
    ).stdout.strip()  # fmt: skip
    try:
        return round(float(out), 1)
    except ValueError:
        return 0.0


def collect() -> dict:
    vids = {}
    for name, f in EXISTING.items():
        p = REPO / "docs" / "videos" / f
        if p.exists():
            vids[name] = p
    for p in sorted(VIDEOS.glob("autoteach-*.mp4")):
        vids[p.stem] = p
    return vids


def readme(vids: dict) -> str:
    rows = "\n".join(
        f"| [{n}](https://huggingface.co/ruslanmv/{n}) | [{n}.mp4]({n}.mp4) | {seconds(p)} s |"
        for n, p in sorted(vids.items())
    )
    return f"""---
license: other
tags:
- bot-mmorpg-ai
- game-ai
- video
---

# 🎬 BOT-MMORPG-AI: the AIs at work

Short videos (30-60 s) of each AI made with
[BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI)'s Premium AutoTeach, answering
on recordings **it never trained on** (new levels, maps, tracks or worlds). The score
counter on screen compares the AI's answer with the game's own truth.

The games are free and open source; their footage keeps the game's licence. No game
files are included. Get each game from its official site (linked on the model page).

| Model | Video | Length |
|---|---|---|
{rows}
"""


def add_card_link(api, name: str) -> bool:
    from huggingface_hub import hf_hub_download

    repo = f"ruslanmv/{name}"
    text = Path(hf_hub_download(repo, "README.md")).read_text(encoding="utf-8")
    if MARK in text:
        return False
    url = f"https://huggingface.co/datasets/{DATASET}/resolve/main/{name}.mp4"
    line = f"\n{MARK}\n## ▶ Watch it work\n\n[A short video of this AI on a recording it never saw]({url}).\n"
    anchor = "\n## Try it"
    text = text.replace(anchor, line + anchor, 1) if anchor in text else text + line
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "README.md"
        f.write_text(text, encoding="utf-8")
        api.upload_file(
            path_or_fileobj=str(f), path_in_repo="README.md", repo_id=repo,
            commit_message="Add evidence video link (BOT-MMORPG-AI admin)",
        )  # fmt: skip
    return True


def main(argv=None) -> int:
    from huggingface_hub import HfApi

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument(
        "--cards", action="store_true", help="also link each video from its model card"
    )
    a = p.parse_args(argv)
    vids = collect()
    api = HfApi()
    api.create_repo(DATASET, repo_type="dataset", private=False, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for n, src in vids.items():
            shutil.copyfile(src, t / f"{n}.mp4")
        (t / "README.md").write_text(readme(vids), encoding="utf-8")
        api.upload_folder(
            folder_path=tmp, repo_id=DATASET, repo_type="dataset",
            commit_message="Evidence videos (BOT-MMORPG-AI admin)",
        )  # fmt: skip
    linked = [n for n in vids if a.cards and add_card_link(api, n)]
    print(
        json.dumps(
            {"dataset": DATASET, "videos": sorted(vids), "cards_linked": linked},
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
