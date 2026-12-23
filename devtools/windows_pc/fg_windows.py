"""Fly the published FlightGear pilot on the owner's Windows PC with real graphics, recorded in HD (job fg_capture).

devtools/play/flightgear_play.py (the play package's own loop, unchanged) was written for Linux: fgfs under
dbus-run-session in an 800x450 Xvfb display, recorded with x11grab, stopped with process groups. This wrapper runs it
as is and swaps only those Linux parts:

* fgfs  -> the installed Windows fgfs.exe with --fg-root (FlightGear 2024.1.8 here; the package was tested on 2020.3)
* the window size -> --window (default 1280x720; the model still gets FlightGear's own screenshot, resized to its input)
* x11grab -> the window's DPI-aware client area of the desktop, kept on top, scaled to --size (same 60 s, 30 fps)
* process-group stop -> terminate the fgfs process

    .venv\\Scripts\\python devtools\\windows_pc\\fg_windows.py --fgfs "E:\\FlightGear 2024.1\\bin\\fgfs.exe" \\
        --fg-root "E:\\FlightGear 2024.1\\data" -- run --bundle <package> --airport KSFO --seeds 7101 --out OUT --video
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [
    str(HERE),
    str(REPO / "devtools" / "play"),
    str(REPO / "devtools" / "sim_games"),
    str(REPO / "src"),
]


def fg_cmd(
    cmd: list, fgfs: str, fg_root: str, window: str, terrasync: str = ""
) -> list:
    """FlightGear's Linux command line made for Windows (no dbus-run-session, Windows exe, fg-root, window size)."""
    if cmd[:2] == ["dbus-run-session", "--"]:
        cmd = cmd[2:]
    out = [fgfs if i == 0 else c for i, c in enumerate(cmd)]
    out = [f"--geometry={window}" if c.startswith("--geometry=") else c for c in out]
    extra = [f"--fg-root={fg_root}"]
    if (
        terrasync
    ):  # scenery download folder (default is on C:, which is small on the owner's PC)
        extra.append(f"--terrasync-dir={terrasync}")
    return [*out, *extra]


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    inner = []
    if "--" in argv:
        i = argv.index("--")
        argv, inner = argv[:i], argv[i + 1 :]
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fgfs", required=True)
    ap.add_argument("--fg-root", required=True)
    ap.add_argument("--window", default="1280x720")
    ap.add_argument(
        "--terrasync-dir",
        default="",
        help="where FlightGear downloads scenery (2024.1 ships only Hawaii/Iceland)",
    )
    ap.add_argument("--size", default="1920x1080", help="video size")
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args(argv)

    import fg_run
    import zad_windows as zw
    from veloren_watch import find_title

    real_popen = subprocess.Popen
    fg_procs = []

    def popen(cmd, *args, **kwargs):
        cmd = list(cmd)
        if cmd and cmd[0] == "dbus-run-session":  # FlightGear
            kwargs.pop("start_new_session", None)
            p = real_popen(
                fg_cmd(cmd, a.fgfs, a.fg_root, a.window, a.terrasync_dir),
                *args,
                **kwargs,
            )
            fg_procs.append(p)
            return p
        if (
            cmd and cmd[0] == "ffmpeg" and "x11grab" in cmd
        ):  # the package's screen recording
            seconds = cmd[cmd.index("-t") + 1]
            video = Path(cmd[-1])
            title = find_title("FlightGear")
            if not title:
                raise RuntimeError("FlightGear window not found")
            zw.raise_window(title)
            time.sleep(0.5)
            rect = zw.client_rect(title)
            print(f"recording {title!r} area {rect} -> {video.name}", flush=True)
            return real_popen(
                zw.desktop_cmd(rect, video, a.fps, a.size, int(float(seconds))),
                *args,
                **kwargs,
            )
        return real_popen(cmd, *args, **kwargs)

    def close(self) -> None:
        self.proc.terminate()
        try:
            self.proc.wait(15)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    class Shim:  # this module's own "subprocess": the real one except Popen (a global patch breaks asyncio)
        def __getattr__(self, name):
            return popen if name == "Popen" else getattr(subprocess, name)

    fg_run.subprocess = Shim()
    fg_run.FG.close = close
    import flightgear_play

    flightgear_play.subprocess = Shim()
    os.environ.setdefault(
        "DISPLAY", "windows-desktop"
    )  # turns on the package's --video branch
    try:
        flightgear_play.main(inner)
    finally:
        for p in fg_procs:
            if p.poll() is None:
                p.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
