"""From a game played on the owner's Windows PC to a tutorial video: upload, check, hand over.

    PC worker:       pc_capture.py upload --game starcraft2 --name skyfleet-live-... FILE.mp4 FILE.json [more files]
    command center:  pc_capture.py list
                     pc_capture.py check starcraft2/skyfleet-live-...

Captures live in the private handoff dataset (ruslanmv/bot-mmorpg-ai-handoff) under pc-captures/<game>/<name>/:
``capture.json`` (pc-capture.v1: every file with its sha256 and size, the game's own provenance json copied in) and the
files themselves. ``check`` re-downloads them and writes ``checked.json``: ok only if every sha256 matches, the video
is >= 30 fps and >= 1280x720, and the bot's hash (when the provenance names one) starts with the frozen hash of that
game's bot. devtools/video_handoff/build_ready.py lists only checked captures for the AI Video Studio session, and the
publishing guardrail still applies (StarCraft II = official_ai_license: owner review per item). Needs HF_TOKEN.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

DATASET = "ruslanmv/bot-mmorpg-ai-handoff"
PREFIX = "pc-captures"
# the frozen bot of each game (from its task doc); a capture of a changed bot is not ok
FROZEN = {
    "starcraft2": "fac31bd1",
    "battlesnake": "8fc0af75",
    "0ad": "71ba5090",
}  # 0 A.D.: the fight harness
MIN_FPS, MIN_W, MIN_H = 30, 1280, 720


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def manifest(game: str, name: str, files: list, job: str = "") -> dict:
    """capture.json for local files (pure; also used by tests)."""
    prov = next(
        (json.loads(Path(f).read_text()) for f in files if str(f).endswith(".json")),
        None,
    )
    return {
        "schema": "pc-capture.v1", "game": game, "name": name, "job": job, "uploaded": _now(), "from": "windows-pc",
        "files": [{"name": Path(f).name, "sha256": sha256(Path(f)), "bytes": Path(f).stat().st_size} for f in files],
        "provenance": prov,
    }  # fmt: skip


def video_info(p: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(p)],
                         capture_output=True, text=True, check=True)  # fmt: skip
    d = json.loads(out.stdout)
    s = d["streams"][0]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    return {"width": s["width"], "height": s["height"], "fps": round(num / max(1, den), 2),
            "seconds": round(float(d["format"]["duration"]), 1)}  # fmt: skip


def check_local(man: dict, folder: Path) -> dict:
    """The command center's check of a downloaded capture (pure; tests call it directly)."""
    problems, videos = [], []
    for f in man["files"]:
        p = folder / f["name"]
        if not p.exists():
            problems.append(f"{f['name']} missing")
        elif sha256(p) != f["sha256"]:
            problems.append(f"{f['name']} does not match its sha256")
        elif p.suffix == ".mp4":
            v = video_info(p)
            videos.append({"name": f["name"], **v})
            if v["fps"] < MIN_FPS or v["width"] < MIN_W or v["height"] < MIN_H:
                problems.append(
                    f"{f['name']} is {v['width']}x{v['height']} at {v['fps']} fps (needs >= 1280x720, 30 fps)"
                )
    if not videos:
        problems.append("no .mp4 video in the capture")
    frozen = FROZEN.get(man["game"])
    prov = man.get("provenance") or {}
    bot = prov.get("bot_sha256") or prov.get("harness_sha256")
    if frozen and bot and not bot.startswith(frozen):
        problems.append(f"bot {bot[:12]} is not the frozen {frozen}")
    return {"schema": "pc-capture-check.v1", "game": man["game"], "name": man["name"], "checked": _now(),
            "ok": not problems, "problems": problems, "videos": videos,
            "label": (man.get("provenance") or {}).get("label", ""), "result": (man.get("provenance") or {}).get("result")}  # fmt: skip


def _api():
    from huggingface_hub import HfApi

    return HfApi()


def upload(a) -> None:
    files = [Path(f) for f in a.files]
    man = manifest(a.game, a.name, files, a.job)
    base = f"{PREFIX}/{a.game}/{a.name}"
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "capture.json").write_text(json.dumps(man, indent=1))
        for f in files:
            (Path(tmp) / f.name).write_bytes(f.read_bytes())
        _api().upload_folder(repo_id=DATASET, repo_type="dataset", folder_path=tmp, path_in_repo=base,
                             commit_message=f"pc capture {a.game}/{a.name}")  # fmt: skip
    print(json.dumps({"uploaded": base, "files": [f["name"] for f in man["files"]]}))


def listing() -> list:
    names = [
        f
        for f in _api().list_repo_files(DATASET, repo_type="dataset")
        if f.startswith(PREFIX + "/")
    ]
    caps = sorted({"/".join(f.split("/")[1:3]) for f in names if f.count("/") >= 3})
    return [
        {"capture": c, "checked": f"{PREFIX}/{c}/checked.json" in names} for c in caps
    ]


def check(a) -> None:
    from huggingface_hub import hf_hub_download

    base = f"{PREFIX}/{a.capture}"
    with tempfile.TemporaryDirectory() as tmp:
        man = json.loads(
            Path(
                hf_hub_download(
                    DATASET, f"{base}/capture.json", repo_type="dataset", local_dir=tmp
                )
            ).read_text()
        )
        for f in man["files"]:
            hf_hub_download(
                DATASET, f"{base}/{f['name']}", repo_type="dataset", local_dir=tmp
            )
        res = check_local(man, Path(tmp) / base)
        out = Path(tmp) / "checked.json"
        out.write_text(json.dumps(res, indent=1))
        _api().upload_file(path_or_fileobj=str(out), path_in_repo=f"{base}/checked.json", repo_id=DATASET,
                           repo_type="dataset", commit_message=f"checked {a.capture}: {'ok' if res['ok'] else 'NOT ok'}")  # fmt: skip
    print(json.dumps(res))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upload")
    u.add_argument("--game", required=True)
    u.add_argument("--name", required=True)
    u.add_argument("--job", default="")
    u.add_argument("files", nargs="+")
    sub.add_parser("list")
    c = sub.add_parser("check")
    c.add_argument("capture", help="<game>/<name>")
    a = p.parse_args(argv)
    if a.cmd == "upload":
        upload(a)
    elif a.cmd == "list":
        print(json.dumps(listing(), indent=1))
    else:
        check(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
