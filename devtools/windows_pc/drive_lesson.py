"""Record the owner's own driving on a console: the capture card's picture and the controller's buttons, on one clock.

    python devtools/windows_pc/drive_lesson.py --minutes 10 [--game "gta6-story"] [--now]

Waits until the player presses R2 (accelerate), beeps, records, and beeps twice at the end. Only reads the card and the controller.
To end early and keep what is there: make an empty file named "stop" in the lesson's folder.
Everything stays on this PC in .dev-data/console_lessons/<time>-<game>:
  video.mp4    1280x720, 30 a second, no sound
  lesson.npz   times (one per picture of the video), pad_t and pad (250 a second: COLUMNS), delay_s (play_delay.py)
A picture that arrived at time t shows what the buttons did at t - delay_s."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[2] / ".dev-data" / "console_lessons"
BUTTONS = ("cross", "circle", "square", "triangle", "l1", "r1", "l2", "r2", "l3", "r3", "up", "down", "left", "right",
           "create", "options", "touchpad", "ps")  # fmt: skip
COLUMNS = ("left_x", "left_y", "right_x", "right_y", "gas", "brake", *BUTTONS)
W, H = 160, 90  # the small gray pictures that only time and check the video


def row(s: dict) -> list:
    held = set(s["held"])
    return [*s["left"], *s["right"], s["r2"], s["l2"], *(float(b in held) for b in BUTTONS)]  # fmt: skip


def buttons_at(times, pad_t, pad, delay_s: float) -> np.ndarray:
    """For every picture, the controller as it was when the picture's moment happened."""
    i = (
        np.searchsorted(np.asarray(pad_t), np.asarray(times) - delay_s, side="right")
        - 1
    )
    return np.asarray(pad)[np.clip(i, 0, len(pad_t) - 1)]


def report(times, light, pad_t, pad, delay_s: float) -> dict:
    t, at = np.asarray(times), buttons_at(times, pad_t, pad, delay_s)
    col = {n: at[:, i] for i, n in enumerate(COLUMNS)}
    gaps, pad_gaps = np.diff(t), np.diff(pad_t)
    out = {
        "minutes": round((t[-1] - t[0]) / 60, 2),
        "pictures_a_second": round((len(t) - 1) / (t[-1] - t[0]), 1),
        "longest_pause_s": round(float(gaps.max()), 2),
        "controller_a_second": round((len(pad_t) - 1) / (pad_t[-1] - pad_t[0])),
        "controller_longest_pause_s": round(float(pad_gaps.max()), 2),
        "dark_share": round(float(np.mean(np.asarray(light) < 20)), 2),
        "black_share": round(float(np.mean(np.asarray(light) < 0.5)), 3),
        "gas_share": round(float(np.mean(col["gas"] > 0.1)), 2),
        "brake_share": round(float(np.mean(col["brake"] > 0.1)), 2),
        "steer_left_share": round(float(np.mean(col["left_x"] < -0.2)), 2),
        "steer_right_share": round(float(np.mean(col["left_x"] > 0.2)), 2),
    }
    out["recording_is_sound"] = bool(out["pictures_a_second"] >= 29
        and out["black_share"] < 0.02 and out["longest_pause_s"] < 0.5
                                     and out["controller_a_second"] >= 100 and out["controller_longest_pause_s"] < 0.5)  # fmt: skip
    return out


def beep(times: int) -> None:
    try:
        import winsound

        for _ in range(times):
            winsound.Beep(880, 250)
    except (ImportError, RuntimeError):
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--name", default="Elgato HD60 X")
    ap.add_argument("--game", default="gta6-story")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--wait-minutes", type=float, default=30)
    ap.add_argument(
        "--delay", type=float, default=0.143, help="measured with play_delay.py"
    )
    ap.add_argument("--now", action="store_true", help="do not wait for R2")
    a = ap.parse_args()
    import gamepad_read

    if not (found := gamepad_read.paths()):
        raise SystemExit("no DualSense with a cable")
    OUT.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(OUT).free < 5e9:
        raise SystemExit("less than 5 GB free on this disk")
    pad = gamepad_read.Pad(found[0])
    if not a.now:
        print("waiting: press R2 in the game to start", flush=True)
        end = time.monotonic() + a.wait_minutes * 60
        while (s := pad.read()) is not None and s["r2"] < 0.5:
            if time.monotonic() > end:
                print("nobody started")
                return 1
        if s is None:
            raise SystemExit("the gamepad is gone")
    game = "".join(c if c.isalnum() or c == "-" else "-" for c in a.game)
    folder = OUT / f"{time.strftime('%Y%m%d-%H%M%S')}-{game}"
    folder.mkdir()
    pad_t, rows, stop = [], [], threading.Event()

    def listen():
        while not stop.is_set() and (s := pad.read()) is not None:
            pad_t.append(time.perf_counter())
            rows.append(row(s))

    # the card's own format: asking the Elgato for nv12 gave black pictures (2026-12-27)
    # one stream of pictures, split in two: the video for learning and tiny pictures whose arrival gives each its time
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "dshow", "-rtbufsize", "512M", "-i", f"video={a.name}",
           "-filter_complex", f"[0:v]select='not(mod(n,2))',split[a][b];[a]scale=1280:720,format=yuv420p[v];[b]scale={W}:{H},format=gray[s]",
           "-map", "[v]", "-fps_mode", "passthrough", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "24", "-bf", "0", str(folder / "video.mp4"),
           "-map", "[s]", "-fps_mode", "passthrough", "-f", "rawvideo", "-"]  # fmt: skip
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # fmt: skip
    ear = threading.Thread(target=listen, daemon=True)
    ear.start()
    times, light, asked = [], [], False
    while len(raw := p.stdout.read(W * H)) == W * H:
        times.append(time.perf_counter())
        light.append(float(np.frombuffer(raw, np.uint8).mean()))
        if len(times) == 1:
            beep(1)
            print("recording", flush=True)
        if not asked and (
            times[-1] - times[0] >= a.minutes * 60
            or not ear.is_alive()
            or (folder / "stop").exists()
        ):
            asked = True
            p.stdin.write(b"q")  # ffmpeg ends the video file properly
            p.stdin.flush()
    said = p.stderr.read().decode(errors="replace").strip()
    p.wait(timeout=30)
    stop.set()
    ear.join(timeout=2)
    beep(2)
    if len(times) < 2:
        print("no picture:", said[-300:])
        return 1
    n = min(len(pad_t), len(rows))
    np.savez_compressed(folder / "lesson.npz", times=np.array(times), light=np.array(light, np.float32), pad_t=np.array(pad_t[:n]),
                        pad=np.array(rows[:n], np.float32), columns=np.array(COLUMNS), delay_s=a.delay)  # fmt: skip
    in_video = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries", "stream=nb_read_packets",
                               "-of", "csv=p=0", str(folder / "video.mp4")], capture_output=True, text=True).stdout.strip()  # fmt: skip
    r = {"folder": str(folder), **report(times, light, pad_t[:n], rows[:n], a.delay), "pictures": len(times), "pictures_in_video": in_video,
         "video_mb": round((folder / "video.mp4").stat().st_size / 1e6), "ffmpeg": said[-300:]}  # fmt: skip
    r["recording_is_sound"] = r["recording_is_sound"] and in_video == str(len(times))
    (folder / "report.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    print(json.dumps(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
