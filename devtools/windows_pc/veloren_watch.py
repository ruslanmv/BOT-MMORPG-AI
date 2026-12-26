"""Veloren watch capture (handoff 11.2): the owner plays on our local server, our time-of-day model labels the video.

Our Veloren model (ruslanmv/autoteach-veloren-time) only WATCHES: it tells dawn / noon / dusk / night from the picture.
We send no input to the game; the owner walks or flies by hand. The server-cli console has no time command, so the
server's own day runs fast instead (day_length minutes per game day): the sky goes through dawn, noon, dusk and night
while the owner plays, and the true time of each frame comes from the server's start_time and the real time elapsed.

    prepare  make the server's data folder (VELOREN_USERDATA) with world_seed, day_length, start_time
    run      start the server (offline, --no-auth, 127.0.0.1), wait for the owner's Veloren window, record it
             (DPI-aware client area, 1280x720, 30 fps), stop the server, then label
    label    model on the video (CUDA if present): centre crop x 300-1100, y 200-550 of 1280x720 (as in training),
             224x98, 2 frames per second -> events.jsonl (t, label, confidence, truth) + accuracy near the trained times

The trained classes are fixed moments (veloren_run.py: dawn 06:00, noon 12:00, dusk 18:45, night 00:30), so the
honest score is on frames whose true time is within --window game-minutes of one of them; all frames are listed too.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

ANCHORS = {
    "dawn": 6 * 60,
    "noon": 12 * 60,
    "dusk": 18 * 60 + 45,
    "night": 30,
}  # game minutes after midnight
CROP = (300, 200, 1100, 550)


def hhmm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 3600 + int(m) * 60


def truth_at(
    seconds_after_ready: float, start_s: float, day_length_min: float
) -> float:
    """Game time of day (minutes after midnight) a number of real seconds after the server was ready."""
    rate = 86400.0 / (day_length_min * 60.0)  # game seconds per real second
    return ((start_s + seconds_after_ready * rate) % 86400.0) / 60.0


def truth_label(minutes: float, window: float) -> str | None:
    """The trained class whose moment is within `window` game-minutes (circular), else None."""
    for name, m in ANCHORS.items():
        d = abs(minutes - m) % 1440
        if min(d, 1440 - d) <= window:
            return name
    return None


def edit_settings(text: str, seed: int, day_length: float, start_s: float) -> str:
    text = re.sub(r"world_seed:\s*\d+", f"world_seed: {int(seed)}", text)
    text = re.sub(r"day_length:\s*[\d.]+", f"day_length: {float(day_length)}", text)
    return re.sub(r"start_time:\s*[\d.]+", f"start_time: {float(start_s)}", text)


def start_server(exe: str, home: Path) -> tuple:
    """Start veloren-server-cli offline; returns (process, wall time when it said it is ready, log lines)."""
    home.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, VELOREN_USERDATA=str(home))
    p = subprocess.Popen([exe, "--no-auth"], cwd=home, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")  # fmt: skip
    lines, ready = [], [None]

    def reader():
        for line in p.stdout:
            lines.append(line)
            if ready[0] is None and "ready to accept connections" in line:
                ready[0] = time.time()

    threading.Thread(target=reader, daemon=True).start()
    t0 = time.time()
    while ready[0] is None and time.time() - t0 < 600 and p.poll() is None:
        time.sleep(0.5)
    if ready[0] is None:
        p.kill()
        raise SystemExit("veloren server did not start:\n" + "".join(lines[-20:]))
    return p, ready[0], lines


def stop_server(p) -> None:
    try:
        p.stdin.write("shutdown immediate\n")
        p.stdin.flush()
        p.wait(timeout=60)
    except Exception:  # noqa: BLE001
        p.kill()


def find_title(part: str) -> str | None:
    """Exact title of the first visible window whose title contains `part`."""
    try:
        import ctypes
        from ctypes import wintypes

        u = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            n = u.GetWindowTextLengthW(h)
            if n and u.IsWindowVisible(h):
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, buf, n + 1)
                if part.lower() in buf.value.lower():
                    found.append(buf.value)
            return True

        u.EnumWindows(cb, 0)
        return found[0] if found else None
    except (AttributeError, OSError):
        return None


def cmd_prepare(a) -> int:
    home = Path(a.home)
    s = home / "server" / "server_config" / "settings.ron"
    if not s.exists():  # first start writes the default settings; stop it again
        p, _, _ = start_server(a.server, home)
        stop_server(p)
    s.write_text(
        edit_settings(
            s.read_text(encoding="utf-8"), a.seed, a.day_length, hhmm(a.start)
        ),
        encoding="utf-8",
    )
    rtsim = home / "server" / "rtsim" / "data.dat"
    if (
        rtsim.exists()
    ):  # made for the default world on the first start: rebuilt for the new seed
        rtsim.unlink()
    print(
        json.dumps(
            {
                "settings": str(s),
                "world_seed": a.seed,
                "day_length_min": a.day_length,
                "start": a.start,
            }
        )
    )
    return 0


def cmd_run(a) -> int:
    import zad_windows as zw

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    p, ready, lines = start_server(a.server, Path(a.home))
    print(
        "server ready on 127.0.0.1:14004 - owner: start Veloren, join 127.0.0.1, hide the chat, then play",
        flush=True,
    )
    rec = None
    try:
        title, t0 = None, time.time()
        while title is None and time.time() - t0 < a.wait:
            title = find_title("Veloren")
            time.sleep(1)
        if title is None:
            raise SystemExit("no Veloren window")
        time.sleep(a.join_s)  # time for the owner to join and spawn
        rect = zw.client_rect(title)
        video = out / "veloren-watch.mp4"
        t_video = time.time()
        rec = subprocess.Popen(
            zw.desktop_cmd(rect, video, 30, "1280x720", int(a.seconds)),
            stdin=subprocess.PIPE,
        )
        rec.wait(timeout=a.seconds + 60)
    finally:
        if rec and rec.poll() is None:
            rec.communicate(b"q", timeout=30)
        stop_server(p)
        (out / "server.log").write_text("".join(lines), encoding="utf-8")
    meta = {"server_ready_unix": ready, "video_start_unix": t_video, "video_offset_s": round(t_video - ready, 3),
            "window_title": title, "capture_area": rect, "seed": a.seed, "day_length_min": a.day_length,
            "start": a.start}  # fmt: skip
    (out / "run.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return label(
        video,
        out,
        a.model,
        meta["video_offset_s"],
        hhmm(a.start),
        a.day_length,
        a.window,
    )


def label(
    video: Path,
    out: Path,
    model_dir: str,
    offset_s: float,
    start_s: float,
    day_length: float,
    window: float,
):
    import numpy as np
    import torch

    sys.path.insert(0, str(REPO / "src"))
    from bot_mmorpg.plugins.ai_training.export import load_bundle

    model, man = load_bundle(Path(model_dir))
    classes = man["label_schema"]["classes"]
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev)
    x0, y0, x1, y1 = CROP
    vf = f"fps=2,scale=1280:720,crop={x1 - x0}:{y1 - y0}:{x0}:{y0},scale=224:98"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout  # fmt: skip
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 98, 224, 3)
    events, near, right = [], 0, 0
    with torch.no_grad():
        for i in range(0, len(frames), 64):
            x = (
                torch.from_numpy(frames[i : i + 64].copy())
                .permute(0, 3, 1, 2)
                .float()
                .div(255)
                .to(dev)
            )
            prob = torch.softmax(model(x), 1).cpu().numpy()
            for j, pr in enumerate(prob):
                t = (i + j) / 2.0
                tod = truth_at(offset_s + t, start_s, day_length)
                tl = truth_label(tod, window)
                k = int(pr.argmax())
                events.append({"t": t, "label": classes[k], "confidence": round(float(pr[k]), 3),
                               "game_time": f"{int(tod // 60):02d}:{int(tod % 60):02d}", "truth": tl})  # fmt: skip
                if tl:
                    near += 1
                    right += classes[k] == tl
    (out / "veloren-watch.events.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in events), encoding="utf-8"
    )
    res = {"schema": "presentation-capture.v1 (veloren watch)", "model": man.get("model_id", model_dir),
           "device": dev, "frames_labelled": len(events), "frames_near_trained_times": near,
           "accuracy_near_trained_times": round(right / near, 3) if near else None,
           "window_game_minutes": window, "video": video.name}  # fmt: skip
    (out / "veloren-watch.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "run"):
        s = sub.add_parser(name)
        s.add_argument("--server", required=True, help="veloren-server-cli.exe")
        s.add_argument("--home", required=True, help="the server's own data folder")
        s.add_argument("--seed", type=int, default=9091)
        s.add_argument(
            "--day-length", type=float, default=4.0, help="real minutes per game day"
        )
        s.add_argument("--start", default="05:00")
    r = sub.choices["run"]
    r.add_argument("--out", required=True)
    r.add_argument(
        "--model", required=True, help="folder with model.pth + student_manifest.json"
    )
    r.add_argument("--seconds", type=float, default=270)
    r.add_argument(
        "--wait",
        type=float,
        default=1800,
        help="seconds to wait for the owner's Veloren window",
    )
    r.add_argument("--join-s", type=float, default=30)
    r.add_argument(
        "--window", type=float, default=30, help="game minutes around a trained time"
    )
    lb = sub.add_parser("label")
    lb.add_argument("--video", required=True)
    lb.add_argument("--out", required=True)
    lb.add_argument("--model", required=True)
    lb.add_argument(
        "--offset-s",
        type=float,
        required=True,
        help="video start minus server ready, real seconds",
    )
    lb.add_argument("--start", default="05:00")
    lb.add_argument("--day-length", type=float, default=4.0)
    lb.add_argument("--window", type=float, default=30)
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        return cmd_prepare(a)
    if a.cmd == "run":
        return cmd_run(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    return label(
        Path(a.video), out, a.model, a.offset_s, hhmm(a.start), a.day_length, a.window
    )


if __name__ == "__main__":
    raise SystemExit(main())
