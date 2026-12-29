"""Show the command center what the capture card sees (owner, 2026-12-27: "you must be able to see our Elgato picture").

    PC:             python devtools/windows_pc/mission_watch.py shot            # prints the file
                    python devtools/windows_pc/hf_ipv4.py devtools/windows_pc/card_picture.py send <file.png>
    command center: python devtools/windows_pc/card_picture.py latest --out <folder>

The picture goes only to the PRIVATE dataset ruslanmv/bot-mmorpg-ai-handoff, as a 1280 px JPEG, and is never published.
``send`` stops if that dataset is not private. Only pictures made by ``shot`` can be sent, never other files of the PC.
"""

from __future__ import annotations

import argparse
import io
import json
import re
from pathlib import Path

DATASET, PREFIX = "ruslanmv/bot-mmorpg-ai-handoff", "pc-pictures"
SHOTS = Path(__file__).resolve().parents[2] / ".dev-data" / "mission_watch" / "screenshots"  # fmt: skip


def _api():
    from huggingface_hub import HfApi

    return HfApi()


def send(file: str, api=None) -> dict:
    from PIL import Image

    path = Path(file).resolve()
    if path.parent != SHOTS.resolve() or not re.fullmatch(r"card-[0-9-]+\.png", path.name):  # fmt: skip
        raise SystemExit(f"only pictures made by 'mission_watch.py shot' can be sent (in {SHOTS})")  # fmt: skip
    api = api or _api()
    if not api.repo_info(DATASET, repo_type="dataset").private:
        raise SystemExit(f"{DATASET} is not private: nothing was sent")
    im = Image.open(path).convert("RGB")
    im.thumbnail((1280, 1280))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    name = f"{PREFIX}/{path.stem}.jpg"
    api.upload_file(path_or_fileobj=buf.getvalue(), path_in_repo=name, repo_id=DATASET, repo_type="dataset",
                    commit_message=f"card picture {path.stem}")  # fmt: skip
    return {"sent": name, "private": True}


def latest(out: str, api=None, download=None) -> dict:
    if download is None:
        from huggingface_hub import hf_hub_download as download
    names = sorted(f for f in (api or _api()).list_repo_files(DATASET, repo_type="dataset") if f.startswith(PREFIX + "/"))  # fmt: skip
    if not names:
        raise SystemExit("the PC has not sent a picture yet")
    return {"file": str(download(DATASET, names[-1], repo_type="dataset", local_dir=out)), "name": names[-1]}  # fmt: skip


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("send").add_argument("file")
    sub.add_parser("latest").add_argument("--out", required=True)
    a = ap.parse_args(argv)
    print(json.dumps(send(a.file) if a.what == "send" else latest(a.out)))


if __name__ == "__main__":
    main()
