"""Prepare the exact files for a standalone Hugging Face model repo, offline."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from devtools.play import factory

# These are release inputs reviewed separately from the benchmark.
# Updating a demo or player requires a fresh review, even with identical weights.
RELEASES = {
    "crafter": {
        "player": "218990b7ca196e3949c3966708f321435f6b15492f3964265964fab6a0e6e04e",
        "evidence": "d9c6fe842aa8b434d3811ef5876282145e237919a1d924ee64f61f6d4036b85d",
        "events": "d0961ff6dfabf93bb206ecfc8eff01d70e77135ba2c8ce40d8f336ec7ed8f0c5",
        "video_revision": "ce83b858620f2f7ff06e7e702179d092d8522079",
        "training_note": (
            "Training used 57,078 labeled tiles from 32 training worlds.\n"
            "During validation the player succeeded on 19 of 20 worlds and died once.\n"
            "The 40 final worlds were held out until the controller was frozen."
        ),
    },
}


def card(recipe, bundle, release):
    from devtools.model_store.admin import card_front_matter

    game = factory.GAMES[recipe.game]
    text = factory.read(
        factory.ROOT / "devtools/games/standalone" / f"{recipe.game}.json"
    )
    # Keep out of recommended desktop results until the corresponding runtime
    # ships. A future pinned public approval overrides this fallback tag.
    meta = SimpleNamespace(
        title=text["title"],
        game=game["title"],
        genre="other",
        summary=text["card_line"],
        score=text["score_line"],
        license=game["licence"].lower(),
        audience="dev",
    )
    header = card_front_matter(meta, architecture=recipe.architecture)
    name = recipe.repo.split("/")[1]
    hub = f"https://huggingface.co/{recipe.repo}/resolve/main"
    videos = (
        "https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-videos/resolve/"
        f"{release['video_revision']}/tutorials/{name}"
    )
    intro = f"""
# {text["title"]}

{text["pitch"]}

[**Download the player**]({hub}/player.zip?download=true) · [Watch the tutorial]({videos}/tutorial-16x9.mp4) · [Watch the Short]({videos}/tutorial-9x16.mp4)

[English captions]({videos}/captions-en.vtt) · [Short captions]({videos}/captions-short-en.vtt) · [Slow gameplay replay]({hub}/evidence.mp4)

**{text["score_line"]}**. {text["verdict"]["detail"]}

## Run it on your computer

Unzip `player.zip` and open the extracted player folder containing `play.py`.
Use Python 3.12. The first install downloads [{game["title"]}]({game["site"]})
and its dependencies. The game runs offline on CPU. No login is needed.
This release is available as a standalone player. Desktop approval is separate.

ZIP SHA-256 `{release["player"]}`

"""
    # Reuse the instructions from the tested archive. Keep preview-only notices
    # inside that immutable archive and explain the current distribution above.
    instructions = (
        (bundle / "README.md")
        .read_text(encoding="utf-8")
        .split("## Windows PowerShell", 1)[1]
    )
    instructions = instructions.replace(
        " Local research candidate only. No public release\nor video rights are granted by the score.",
        "",
    )
    return (
        header
        + intro
        + "## Windows PowerShell"
        + instructions
        + f"""
{release["training_note"]}

The development note inside the ZIP predates this public release. The model
license covers the weights. The player source includes its own license.

Review the paired results in [evaluation.json](https://huggingface.co/{recipe.repo}/blob/main/evaluation.json), the action
logs in [play-events](https://huggingface.co/{recipe.repo}/tree/main/play-events) and the [release checksums](https://huggingface.co/{recipe.repo}/blob/main/factory.json).
The tutorial uses a separate demonstration world. It shows each observation
for longer so you can follow the decisions.
"""
    )


def stage(args):
    recipe = factory.RECIPES[args.game]
    release = RELEASES[recipe.game]
    demo = args.demo / "private-evidence.mp4"
    events = args.demo / "events.json"
    if (
        factory.sha(args.player) != release["player"]
        or factory.sha(demo) != release["evidence"]
        or factory.sha(events) != release["events"]
    ):
        raise ValueError("unreviewed player, recording or demo log")
    if not re.fullmatch("[0-9a-f]{40}", release["video_revision"]):
        raise ValueError("expected a pinned tutorial revision")
    length = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=duration",
            "-of",
            "csv=p=0",
            str(demo.resolve()),
        ],
        timeout=30,
    )
    log = factory.read(events)
    if not 30 <= float(length) <= 60 or log["seed"] in recipe.seeds:
        raise ValueError("require a separate 30–60 second demonstration")
    if args.out.exists():
        raise FileExistsError(args.out)
    with tempfile.TemporaryDirectory() as tmp:
        bundle, stage = Path(tmp) / "bundle", Path(tmp) / "stage"
        report = factory.build(recipe, args.root, bundle, args.player)
        stage.mkdir()
        # Explicit allowlist. No game installation, raw footage or loose code.
        for filename in (
            "player.zip",
            "model.pth",
            "student_manifest.json",
            "play_manifest.json",
            "evaluation.json",
            "summary.json",
        ):
            shutil.copyfile(bundle / filename, stage / filename)
        (stage / "play-events").mkdir()
        for seed in recipe.seeds:
            path = Path("play-events") / f"play-events-{seed}.jsonl"
            shutil.copyfile(bundle / path, stage / path)
        shutil.copyfile(demo, stage / "evidence.mp4")
        shutil.copyfile(events, stage / "demo-events.json")
        (stage / "README.md").write_text(
            card(recipe, bundle, release), encoding="utf-8"
        )
        files = {
            f.relative_to(stage).as_posix(): factory.sha(f)
            for f in sorted(stage.rglob("*"))
            if f.is_file()
        }
        if (files["player.zip"], files["evidence.mp4"], files["demo-events.json"]) != (
            release["player"],
            release["evidence"],
            release["events"],
        ):
            raise ValueError("release changed during staging")
        manifest = dict(
            schema="play-release.v1",
            **report,
            demo_seed=log["seed"],
            video_revision=release["video_revision"],
            files=files,
        )
        (stage / "factory.json").write_text(json.dumps(manifest, indent=2) + "\n")
        shutil.copytree(stage, args.out)
    print(f"Staged {recipe.repo} in {args.out}. No upload or desktop approval.")
    print("factory.json SHA-256", factory.sha(args.out / "factory.json"))
