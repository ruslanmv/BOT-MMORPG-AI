"""Record one game window on the owner's PC (any game): only the window's own pixels (default), 30 fps, no overlay.

    python devtools/windows_pc/game_record.py --title "Rocket League" --seconds 330 --out E:/botmmo-footage/rl/match1.mp4

Same method that worked for 0 A.D. (zad_windows.py): wait for the window, keep it on top while filming, measure its
client area in physical pixels (DPI-aware, so 125 % display scaling is handled), record that desktop rectangle with
ffmpeg and scale it to --size. Stops after --seconds (or Ctrl+C) with 'q' so the mp4 is finalized. Writes a small
provenance json next to the video. Sends no input to the game.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[2]

import zad_windows as zw  # noqa: E402


def window_cmd(
    match: str,
    by_exe: bool,
    out: Path,
    fps: int,
    size: str,
    seconds: int,
    quality: str = "normal",
) -> list:
    """ffmpeg gfxcapture (Windows Graphics Capture): only the matched window's pixels, cursor hidden."""
    key = "window_exe" if by_exe else "window_title"
    w = size.split("x")[0]
    src = (f"gfxcapture={key}={match}:capture_cursor=0:max_framerate={fps},hwdownload,format=bgra,"
           f"scale={w}:-2,format=yuv420p")  # fmt: skip
    if (
        quality == "high"
    ):  # private recordings in video quality: the graphics card encodes, so the CPU stays free
        enc = ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "19", "-b:v", "0",
               "-profile:v", "high", "-g", str(2 * fps), "-movflags", "+faststart"]  # fmt: skip
    else:
        enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
    return ["ffmpeg", "-hide_banner", "-v", "error", "-y", "-filter_complex", src, "-t", str(seconds), "-r", str(fps),
            *enc, str(out)]  # fmt: skip


def python_for_inputs() -> str:
    """The input recorder needs numpy and pynput: the repo's .venv (or BOTMMO_PYTHON), else this Python."""
    import os

    env = os.environ.get("BOTMMO_PYTHON")
    if env:
        return env
    rel = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    # a git worktree has no .venv of its own: use the main checkout's (the first entry of `git worktree list`)
    for base in (ROOT, _main_checkout()):
        if base and (base / ".venv" / rel).exists():
            return str(base / ".venv" / rel)
    return sys.executable


def _main_checkout():
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "worktree", "list", "--porcelain"],
                             capture_output=True, text=True, timeout=10).stdout  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return None
    first = next(
        (ln[9:] for ln in out.splitlines() if ln.startswith("worktree ")), None
    )
    return Path(first) if first else None


def start_inputs(a, out: Path):
    """--inputs: record the owner's own mouse and keys in the base program's format, next to the video."""
    if not getattr(a, "inputs", False):
        return None
    if not a.exe:
        raise SystemExit("--inputs needs --exe (the game's program file)")
    cmd = [python_for_inputs(), str(ROOT / "devtools/pc_control/input_record.py"), "--exe", a.exe,
           "--seconds", str(a.seconds), "--fps", str(a.fps), "--out", str(out.with_suffix(".inputs.npz"))]  # fmt: skip
    return subprocess.Popen(cmd)


def finish(proc, seconds: float) -> bool:
    """Wait for ffmpeg and close the video. True when it ended well or was stopped by us."""
    stopped = False
    try:
        proc.wait(timeout=seconds + 60)
    except (KeyboardInterrupt, subprocess.TimeoutExpired):
        stopped = True
    finally:
        if proc.poll() is None:
            proc.communicate(b"q", timeout=30)
    return stopped or proc.returncode == 0


def usable(out: Path, ended_well: bool) -> bool:
    """A file alone is no recording: ffmpeg can fail and leave an empty or broken one."""
    good = ended_well and out.exists() and out.stat().st_size > 0
    if not good:
        print(f"ERROR: no usable recording in {out.name}", file=sys.stderr)
    return good


def record_window(a, out: Path) -> int:
    import re

    match = "(?i)" + re.escape(a.exe) if a.exe else "^" + re.escape(a.title) + "$"
    t0 = time.time()
    while time.time() - t0 < a.wait and not (a.exe or zw.client_rect(a.title)):
        time.sleep(1)
    inputs = start_inputs(a, out)
    t_video = time.time()
    proc = subprocess.Popen(
        window_cmd(match, bool(a.exe), out, a.fps, a.size, int(a.seconds), a.quality),
        stdin=subprocess.PIPE,
    )
    good = usable(out, finish(proc, a.seconds))
    meta = {"schema": "pc-game-capture.v1", "method": "windows-graphics-capture (window pixels only)",
            "window": a.exe or a.title, "size": a.size, "fps": a.fps, "seconds": a.seconds, "video": out.name, "usable": good,
            "video_sha256": hashlib.sha256(out.read_bytes()).hexdigest() if out.exists() else None,
            "note": "the game window's own pixels; no desktop, no cursor, no overlay, no input sent to the game",
            "video_t_start": t_video}  # fmt: skip
    if inputs is not None:
        code = inputs.wait(timeout=120)
        npz = out.with_suffix(".inputs.npz")
        if code == 0 and npz.exists():
            meta["inputs"] = npz.name
        else:  # never a silent video-only recording when inputs were asked for
            meta["inputs"] = None
            meta["inputs_error"] = (
                f"input_record.py exited {code}; see its output (Python: {python_for_inputs()})"
            )
            print("WARNING: " + meta["inputs_error"], file=sys.stderr)
    out.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta))
    return 0 if good else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--title", required=True, help="the game window's exact title")
    ap.add_argument("--seconds", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument(
        "--wait", type=float, default=300, help="seconds to wait for the window"
    )
    ap.add_argument(
        "--on-top",
        action="store_true",
        help="keep the game window on top while filming (desktop method only)",
    )
    ap.add_argument(
        "--method",
        choices=("window", "desktop"),
        default="window",
        help="window (default): Windows Graphics Capture of the game window's own pixels, correct even when other "
        "windows cover it, so videos never show the desktop; desktop: the old screen-rectangle method",
    )
    ap.add_argument(
        "--exe",
        default=None,
        help="match the window by executable name (e.g. dota2.exe) instead of its title",
    )
    ap.add_argument(
        "--quality",
        choices=("normal", "high"),
        default="normal",
        help="high: 60 pictures a second at full size, encoded by the NVIDIA card (private recordings that look like "
        "a real video); use with --size 1920x1080 --fps 60",
    )
    ap.add_argument(
        "--inputs",
        action="store_true",
        help="also record the owner's own mouse and keys (base program format) to <out>.inputs.npz; needs --exe",
    )
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if a.method == "window":
        return record_window(a, out)
    t0, rect = time.time(), None
    while time.time() - t0 < a.wait and rect is None:
        found = zw.raise_window(a.title) if a.on_top else bool(zw.client_rect(a.title))
        if found:
            time.sleep(2)
            rect = zw.client_rect(a.title)
        time.sleep(0.5)
    if rect is None:
        raise SystemExit(f"no window titled {a.title!r}")
    proc = subprocess.Popen(
        zw.desktop_cmd(rect, out, a.fps, a.size, int(a.seconds)), stdin=subprocess.PIPE
    )
    good = usable(out, finish(proc, a.seconds))
    meta = {
        "schema": "pc-game-capture.v1",
        "window_title": a.title,
        "capture_area": rect,
        "size": a.size,
        "fps": a.fps,
        "seconds": a.seconds,
        "video": out.name,
        "usable": good,
        "video_sha256": hashlib.sha256(out.read_bytes()).hexdigest()
        if out.exists()
        else None,
        "note": "screen recording of the game window; no overlay, no input sent to the game",
    }
    out.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta))
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
