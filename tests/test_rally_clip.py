"""Private replay contract, using only invented telemetry and a toy road."""

import hashlib
import json
import math
import shutil
import subprocess

from PIL import Image
import pytest

from devtools.game_factory import rally_clip as clip


def _toy_trace():
    return {
        "hz": 10,
        "seed": 801,
        "route": [[420, -300], [430, -300], [440, -300]],
        "goals": [[425, -300], [430, -300], [435, -300], [440, -300]],
        "student": [
            [420, -300, 0, 1, 0, 10, 0, 0, 1, 0, -0.5, 1, 0, 0],
            [421, -300, 0, 1, 0, 10, 0, 0, 0, 0, 0.5, 0, 1, 0],
            [422, -300, 0, 1, 0, 10, 0, 0, 1, 0, 0, 0, 0, 0],
        ],
    }


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("route", []),
        ("route", [[420, -300, 1]]),
        ("route", [[420, -300]] * 4001),
        ("route", [[1101, -300]]),
        ("student", [[420, -300] + [0] * 11]),
        ("student", [[420, -300] + [0] * 11 + [math.nan]]),
        ("student", [[420, -300] + [0] * 12] * 1502),
        ("goals", [[420, -300]] * 3),
        ("hz", 20),
        ("seed", 802),
    ],
)
def test_invalid_telemetry_never_reaches_encoder(tmp_path, field, bad):
    trace = tmp_path / "toy.json"
    target = tmp_path / "clip.mp4"
    trace.write_text(json.dumps({**_toy_trace(), field: bad}))
    with pytest.raises(ValueError):
        clip.render(trace, target)
    assert not target.exists()


def test_refuse_non_mp4_and_preserve_existing_output(tmp_path):
    trace = tmp_path / "toy.json"
    trace.write_text(json.dumps(_toy_trace()))
    assert clip._load(trace) == _toy_trace()
    output = tmp_path / "existing.mp4"
    output.write_bytes(b"keep")
    for path in (output, tmp_path / "movie.avi"):
        with pytest.raises(ValueError, match="new .mp4"):
            clip.render(trace, path)
    assert output.read_bytes() == b"keep"


def test_replay_labels_follow_observations_and_do_not_invent_a_finish(monkeypatch):
    labels = []
    monkeypatch.setattr(
        clip, "_label", lambda _draw, _pos, text, *_: labels.append(text)
    )
    data = _toy_trace()
    data["student"] = [data["student"][1]] * 32
    world = Image.new("RGB", (1700, 1200))
    clip._frame(world, data, 30)
    assert {"Off road", "36", "0:03.0", "Forced steering + throttle"} <= set(labels)
    assert any("Telemetry replay" in label for label in labels)
    labels.clear()
    clip._frame(world, data, 31)
    assert "DRIVE ENDED" in labels
    assert "Forced steering + throttle" not in labels
    assert not any("FINISH" in label for label in labels)
    labels.clear()
    data["student"][-1] = [*data["student"][-1][:-1], 4]
    clip._frame(world, data, 31)
    assert any("FINISH" in label for label in labels)


def test_ffmpeg_silent_three_times_replay_and_two_second_hold(tmp_path):
    if not all(shutil.which(cmd) for cmd in ("ffmpeg", "ffprobe")):
        pytest.skip("Optional FFmpeg tools unavailable")
    if b"libx264 " not in subprocess.check_output(
        ["ffmpeg", "-hide_banner", "-encoders"]
    ):
        pytest.skip("FFmpeg lacks the replay encoder")
    try:
        for bold in (True, False):
            clip._font(16, bold)
    except OSError:
        pytest.skip("Optional replay fonts unavailable")
    trace = tmp_path / "toy.json"
    trace.write_text(json.dumps(_toy_trace()))
    output = tmp_path / "private" / "replay.mp4"
    result = clip.render(trace, output)
    assert result["sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert result["playback_speed"] == 3 and result["fps"] == 30
    assert result["frames"] == len(_toy_trace()["student"]) + 60
    streams = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-count_frames",
                "-show_streams",
                "-of",
                "json",
                str(output),
            ]
        )
    )["streams"]
    assert [s["codec_type"] for s in streams] == ["video"]
    stream = streams[0]
    assert (stream["width"], stream["height"]) == (1280, 720)
    assert stream["avg_frame_rate"] == "30/1"
    assert int(stream["nb_read_frames"]) == result["frames"]
    assert list(output.parent.iterdir()) == [output]
