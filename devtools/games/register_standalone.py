"""Verify a published player and both Studio cuts, then update only its website entry.

    python -m devtools.games.register_standalone --game crafter --revision MODEL_COMMIT \
        --player-sha256 ZIP_SHA256 [--video-revision DATASET_COMMIT] [--dry-run]

The local recipe supplies editorial text. Releases are pinned to public Hub commits.
No downloads are executed, extracted or saved. The desktop registry is untouched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import urllib.request
from pathlib import Path

if __package__:
    from . import sync_catalog as sc
else:
    import sync_catalog as sc

RECIPES = Path(__file__).with_name("standalone")


def fetch(url):
    with urllib.request.urlopen(url, timeout=90) as response:
        return response.read()


def checked(url, digest):
    data = fetch(url)
    if not data or hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"SHA-256 mismatch for {url}")
    return data


def duration(data):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            "-i",
            "pipe:0",
        ],
        input=data,
        capture_output=True,
        check=True,
        timeout=60,
    )
    return float(result.stdout)


def tutorial(repo, weights, revision):
    base = sc.video_base(revision)
    folder = f"tutorials/{repo.split('/')[-1]}/"
    info = json.loads(fetch(base + folder + "tutorial.json"))
    hashes, durations = {}, {}
    for cut in info["videos"]:
        captions = cut["captions"]
        for item in (cut, captions, captions["vtt"]):
            hashes[base + item["path"]] = item["sha256"]
        hashes[base + cut["thumbnail"]] = cut["thumbnail_sha256"]

    def verify(url):
        if url not in hashes:
            return False
        data = checked(url, hashes.pop(url))
        if url.endswith(".mp4"):
            durations[url] = duration(data)
        return True

    block = sc.tutorial_block(
        info,
        verify,
        durations.__getitem__,
        expected_repo=repo,
        expected_weights=weights,
        video_revision=revision,
    )
    if not block["short"]:
        raise SystemExit("missing approved Short")
    # The gallery uses VTT, but Studio publishes a separate SRT for each cut too.
    for url in list(hashes):
        if not re.fullmatch(re.escape(base + folder) + r"[A-Za-z0-9_-]+\.srt", url):
            raise SystemExit(f"unexpected tutorial file {url}")
        verify(url)
    return block


def entry(game, revision, player_sha256, video_revision):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", game):
        raise SystemExit("invalid game id")
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or not re.fullmatch(
        r"[a-f0-9]{64}", player_sha256
    ):
        raise SystemExit("expected a full model commit and ZIP SHA-256")
    g = json.loads((RECIPES / f"{game}.json").read_text(encoding="utf-8"))
    if not (sc.REPO / "docs" / g["cover"]).is_file():
        raise SystemExit(f"missing cover {g['cover']}")
    gid = f"{game}-play"
    model = f"autoteach-{gid}"
    repo = f"ruslanmv/{model}"
    home = f"https://huggingface.co/{repo}"
    base = f"{home}/resolve/{revision}/"
    factory = json.loads(fetch(base + "factory.json"))
    if factory.get("schema") != "play-release.v1":
        raise SystemExit("unknown factory release schema")
    if (factory.get("repo"), factory.get("game")) != (repo, game):
        raise SystemExit("release identity mismatch")
    if factory.get("controller") not in {"hybrid", "learned"}:
        raise SystemExit("expected a tested model player")
    files = factory["files"]
    if files["player.zip"] != player_sha256:
        raise SystemExit("player.zip differs from the reviewed build")
    weights = files["model.pth"]
    play = json.loads(checked(base + "play_manifest.json", files["play_manifest.json"]))
    if (
        play.get("schema") != "play-package.v1"
        or play.get("kind") != "runnable"
        or play.get("game_id") != game
        or play.get("controller", {}).get("kind") != factory["controller"]
        or play.get("evidence", {}).get("verdict") != "PASS"
    ):
        raise SystemExit("missing passing play evidence")
    freeze = sc.REPO / "devtools" / game / "freeze.json"
    if freeze.is_file() and json.loads(freeze.read_text(encoding="utf-8"))["weights"] != weights:
        raise SystemExit("weights differ from frozen evaluation")
    manifest = json.loads(
        checked(base + "student_manifest.json", files["student_manifest.json"])
    )
    if (manifest["game_id"], manifest["model_id"], manifest["weights_sha256"]) != (
        game,
        model,
        weights,
    ):
        raise SystemExit("student identity mismatch")
    checked(base + "model.pth", weights)
    video_revision = video_revision or factory.get("video_revision")
    if not video_revision or video_revision != factory.get("video_revision"):
        raise SystemExit("tutorial revision differs from the release")
    g.update(
        id=gid,
        repo=repo,
        kind="runnable",
        audience="public",
        listed=True,
        links={"ai": home, "game": g.pop("game_url")},
        screenshots=[],
        standalone=dict(
            revision=revision,
            weights_sha256=weights,
            player_sha256=player_sha256,
            video_revision=video_revision,
        ),
    )
    g["media"] = sc.standalone_media(
        g, lambda url: bool(checked(url, files[url.split("/")[-1]]))
    )
    g["tutorial"] = tutorial(repo, weights, video_revision)
    return g


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("--game", required=True)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--player-sha256", required=True)
    cli.add_argument("--video-revision")
    cli.add_argument("--dry-run", action="store_true")
    args = cli.parse_args(argv)
    g = entry(args.game, args.revision, args.player_sha256, args.video_revision)
    catalog = json.loads(sc.CATALOG.read_text(encoding="utf-8"))
    games = catalog["games"]
    matches = [
        i
        for i, old in enumerate(games)
        if old["id"] == g["id"] or old.get("repo") == g["repo"]
    ]
    if matches:
        old = games[matches[0]]
        if (
            len(matches) != 1
            or old["id"] != g["id"]
            or old.get("repo") != g["repo"]
            or not old.get("standalone")
            or not old.get("listed")
        ):
            raise SystemExit("conflicting or withdrawn catalog entry")
        games[matches[0]] = {**old, **g}
    else:
        games.insert(0, g)
    if args.dry_run:
        print(json.dumps(g, ensure_ascii=False, indent=2))
    else:
        pending = sc.CATALOG.with_suffix(".json.tmp")
        pending.write_text(
            json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        pending.replace(sc.CATALOG)
        print(f"Registered {g['repo']} at {args.revision}")


if __name__ == "__main__":
    main()
