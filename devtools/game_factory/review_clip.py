"""Private silent MP4 of all three practice shots through the app's registered player."""

from __future__ import annotations

import argparse
import base64
import io
import os
import secrets
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

GAMES = ("foobillard", "foobillard_multi")
SEEDS = (17, 18, 19)


def _shots(game, root, work):
    """Use authenticated Play and keep the exact adapter that ran, without resimulation."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay import factory_preview
    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    policy = factory_preview._foobillard(root / factory_preview.FOLDER / game, game)
    manager = PlayManager(work)
    token = secrets.token_urlsafe(24)
    app = FastAPI()
    app.include_router(make_play_router(expected_token=token, manager=manager))
    try:
        with TestClient(app, headers={"x-auth-token": token}) as client:
            for seed in SEEDS:
                adapter = policy.adapter_factory()
                manager.register(
                    replace(policy, adapter_factory=lambda adapter=adapter: adapter)
                )
                response = client.post(
                    "/play/start", json=dict(policy_id=policy.policy_id, seed=seed)
                )
                response.raise_for_status()
                deadline = time.monotonic() + 30
                while response.json()["state"] in ("starting", "running"):
                    if time.monotonic() > deadline:
                        raise TimeoutError("Practice shot timed out")
                    time.sleep(0.2)
                    response = client.get("/play/status")
                    response.raise_for_status()
                status = response.json()
                if (
                    status["state"] != "finished"
                    or status.get("reason") != "done"
                    or status.get("seed") != seed
                    or status.get("policy_id") != policy.policy_id
                    or not status.get("game", {}).get("done")
                ):
                    raise ValueError(f"Practice shot {seed} did not finish")
                yield seed, adapter, status["game"]
    finally:
        manager.stop()


def _frames(game, root, work):
    from PIL import Image, ImageDraw

    from bot_mmorpg.plugins.gameplay.games import foobillard, foobillard_multi

    multi = game == "foobillard_multi"
    title = "Split the pack" if multi else "Sink the 9"
    for seed, adapter, status in _shots(game, root, work):
        result = adapter.result
        last = len(result.frames) - 1
        # Both native helpers sample at 50 Hz. Take every fourth sample and always
        # include the final position, even when the last shot was a scratch.
        for index in (*range(0, last, 4), last):
            if multi:
                image = foobillard_multi.render(result, index, adapter.choice)
            else:
                uri = foobillard._image(
                    result.frames, index, adapter.choice, result.scratch, result.potted
                )
                image = Image.open(io.BytesIO(base64.b64decode(uri.split(",")[1])))
            canvas = Image.new("RGB", (800, 608), "#0d1e26")
            canvas.paste(image, (0, (608 - image.height) // 2))
            draw = ImageDraw.Draw(canvas)
            text = foobillard_multi._text
            text(draw, (156, 28), "BOT-MMORPG-AI", 23, "#80edde")
            text(draw, (618, 28), f"PRIVATE   /   PRACTICE {seed}", 19)
            label = f"FooBillard++   /   {title}"
            if index == last:
                label = status["outcome"]
            text(draw, (400, 579), label, 23)
            yield canvas.tobytes(), 20 if index == last else 12 if index == 0 else 1
        print(seed, status["outcome"])


def save(game, app_root, output):
    root, output = Path(app_root).resolve(), Path(output).absolute()
    if game not in GAMES or output.suffix.lower() != ".mp4":
        raise ValueError("Choose a supported game and an MP4 file")
    if os.path.lexists(output):
        raise FileExistsError("Choose a new clip name")
    if root in output.resolve().parents:
        raise ValueError("Save the private clip outside the app root")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        stage = work / "practice.mp4"
        cmd = [
            "ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", "800x608", "-r", "25/2", "-i", "pipe:0", "-an", "-c:v", "libx264",
            "-preset", "veryfast", "-threads", "1", "-crf", "18", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(stage),
        ]  # fmt: skip
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            for frame, count in _frames(game, root, work):
                for _ in range(count):
                    encoder.stdin.write(frame)
        if encoder.returncode or not stage.stat().st_size:
            raise RuntimeError("Could not encode the complete clip")
        stage.chmod(0o600)
        # Atomic, same filesystem, never replaces an existing file.
        os.link(stage, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", choices=GAMES)
    parser.add_argument("--app-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    save(args.game, args.app_root, args.output)


if __name__ == "__main__":
    main()
