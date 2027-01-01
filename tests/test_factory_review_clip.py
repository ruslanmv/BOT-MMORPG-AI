"""Private clip delivery. No native engine or scored tables."""

import hashlib
import io
import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from devtools.game_factory import review_clip as clip
from bot_mmorpg.plugins.gameplay import factory_preview, games
from bot_mmorpg.plugins.gameplay.adapter import ActionSpec, GameAdapter, Observation


@pytest.mark.parametrize("game", clip.GAMES)
def test_verified_policy_plays_all_three_including_misses(tmp_path, monkeypatch, game):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    calls = []

    class Adapter(GameAdapter):
        game_id = "foobillard"

        def reset(self, seed, challenge):
            assert challenge == "play"
            self.seed, self.done = seed, False
            return self.observe()

        def observe(self):
            return Observation(0, 0)

        def allowed_actions(self):
            return [ActionSpec("aim")]

        def step(self, action):
            if action["aim"]:
                calls.append((self.seed, action["aim"]))
                self.done = True

        def stop(self):
            pass

        def status(self):
            return dict(
                done=self.done,
                success=self.seed == 17,
                outcome="Pot" if self.seed == 17 else "Miss",
            )

    folder = tmp_path / "app" / factory_preview.FOLDER / game
    folder.mkdir(parents=True)
    data = b'{"choice": 0.3}'
    weights = hashlib.sha256(data).hexdigest()
    report = json.dumps(
        dict(
            schema="factory-score.v1", game=game, weights_sha256=weights, verdict="PASS"
        )
    ).encode()
    (folder / "student.json").write_bytes(data)
    (folder / "report.json").write_bytes(report)
    monkeypatch.setitem(
        factory_preview.PINS, game, (weights, hashlib.sha256(report).hexdigest())
    )
    module = SimpleNamespace(
        ready=lambda: True,
        FoobillardAdapter=Adapter,
        make_policy=lambda data: lambda obs: {"aim": data["choice"]},
        MAX_STEPS=5,
    )
    monkeypatch.setattr(games, game, module, raising=False)

    def run():
        return list(clip._shots(game, tmp_path / "app", tmp_path / "work"))

    shots = run()
    assert calls == [(17, 0.3), (18, 0.3), (19, 0.3)]
    assert [s["outcome"] for _, _, s in shots] == ["Pot", "Miss", "Miss"]
    module.ready = lambda: False
    with pytest.raises(ValueError, match="unavailable"):
        run()
    module.ready = lambda: True
    (folder / "student.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="changed"):
        run()
    assert len(calls) == 3


def test_rejects_output_in_app_and_existing_file_without_starting(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        clip.save("foobillard", tmp_path, tmp_path / "factory-previews" / "new.mp4")
    path = tmp_path / "old.mp4"
    path.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        clip.save("foobillard", tmp_path / "app", path)
    assert path.read_bytes() == b"keep"


def test_mid_capture_failure_never_publishes_partial_clip(tmp_path, monkeypatch):
    def interrupted(*args):
        yield b"first", 1
        raise RuntimeError("interrupted")

    class Encoder:
        def __init__(self, cmd, stdin):
            self.stdin = io.BytesIO()
            (tmp_path / cmd[-1]).write_bytes(b"partial")

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    monkeypatch.setattr(clip, "_frames", interrupted)
    monkeypatch.setattr(subprocess, "Popen", Encoder)
    with pytest.raises(RuntimeError, match="interrupted"):
        clip.save("foobillard", tmp_path / "app", tmp_path / "review.mp4")
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(
    not all(map(shutil.which, ("ffmpeg", "ffprobe"))), reason="needs ffmpeg"
)
def test_silent_video_frame_count(tmp_path, monkeypatch):
    monkeypatch.setattr(clip, "_frames", lambda *_: [(bytes(800 * 608 * 3), 4)])
    out = tmp_path / "review.mp4"
    clip.save("foobillard", tmp_path / "app", out)
    data = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,nb_frames",
            "-of",
            "json",
            str(out),
        ]
    )
    assert json.loads(data)["streams"] == [{"codec_type": "video", "nb_frames": "4"}]
