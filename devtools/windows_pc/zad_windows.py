"""Run the frozen 0 A.D. fight harness (devtools/sim_games/zad_fight.py) on the owner's Windows PC, optionally filmed.

zad_fight.py is frozen by hash (71ba5090...) and starts the Linux game as /usr/games/pyrogenesis. This wrapper leaves
the file untouched and only swaps that one program path for the Windows build (A26, the version of the logged final
test), then calls its main() with the same arguments. With --film it also opens the game window at --size and records
it with ffmpeg (same WindowRecorder as sc2_live.py: starts when the window exists, stops with 'q'). No overlay.

    .venv\\Scripts\\python devtools\\windows_pc\\zad_windows.py --pyrogenesis E:\\0AD-A26\\binaries\\system\\pyrogenesis.exe \\
        --client E:\\0ad-download\\src\\0ad-0.0.26-alpha\\source\\tools\\rlclient\\python \\
        --seeds 103 --policies focus_retreat --variety --enemy-policy stalled --steps 1500 --out E:\\botmmo-results\\0ad-check1
    (add --film --video E:\\botmmo-footage\\0ad\\fight-s103.mp4 to record the game window)

The client folder is the A26 source's source/tools/rlclient/python (official 0ad-0.0.26-alpha-unix-build.tar.xz).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HARNESS = REPO / "devtools" / "sim_games" / "zad_fight.py"
LINUX_GAME = "/usr/games/pyrogenesis"
FROZEN = "71ba50906d4bb466"


def harness_sha() -> str:
    return hashlib.sha256(HARNESS.read_bytes()).hexdigest()


def game_cmd(cmd: list, exe: str, size: str | None) -> list:
    """The harness's game command with the Windows program (and, when filming, a fixed window size)."""
    if not cmd or cmd[0] != LINUX_GAME:
        return cmd
    out = [exe, *cmd[1:]]
    if size:
        # 0 A.D. starts fullscreen and then ignores -xres; a fullscreen OpenGL window that is not in front
        # draws nothing that a screen capture can see. Windowed, English (the PC's locale is Spanish).
        w, h = size.lower().split("x")
        out += ["-conf=windowed:true", "-conf=locale:en_US", f"-xres={w}", f"-yres={h}"]
    return out


def client_rect(title: str):
    """The window's drawing area in physical screen pixels (x, y, w, h), or None.

    0 A.D. is DPI-aware: at 125 % display scaling a 1280x720 window draws 1600x900 real pixels, and ffmpeg's
    window capture ("title=") mixed the two scales (the game in one corner, black around it). Recording the
    desktop rectangle measured here in physical pixels gave the full, sharp picture.
    """
    try:
        import ctypes
        from ctypes import wintypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except OSError:
            pass  # already set for this process
        u = ctypes.windll.user32
        hwnd = u.FindWindowW(None, title)
        if not hwnd:
            return None
        r, p = wintypes.RECT(), wintypes.POINT(0, 0)
        u.GetClientRect(hwnd, ctypes.byref(r))
        u.ClientToScreen(hwnd, ctypes.byref(p))
        w, h = r.right - r.left, r.bottom - r.top
        return (p.x, p.y, w // 2 * 2, h // 2 * 2) if w > 0 and h > 0 else None
    except (AttributeError, OSError):
        return None


def desktop_cmd(
    rect: tuple, video: Path, fps: int, size: str, max_seconds: int = 3600
) -> list:
    """ffmpeg recording one rectangle of the desktop, scaled to the video size (same shape, no overlay)."""
    x, y, w, h = rect
    return ["ffmpeg", "-loglevel", "error", "-y", "-f", "gdigrab", "-draw_mouse", "0", "-framerate", str(fps),
            "-offset_x", str(x), "-offset_y", str(y), "-video_size", f"{w}x{h}", "-i", "desktop",
            "-t", str(max_seconds), "-vf", f"scale={size.replace('x', ':')}", "-c:v", "libx264", "-crf", "20",
            "-pix_fmt", "yuv420p", str(video)]  # fmt: skip


def raise_window(title: str) -> bool:
    """Find the game window and keep it on top while it is filmed (screen capture records whatever is in front).

    First PC run (2026-12-23): 0 A.D. opened behind the Battle.net window and Windows does not let a background
    program take the foreground, so the video showed Battle.net. HWND_TOPMOST is allowed for one's own window.
    """
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return False
        # HWND_TOPMOST = -1; SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW = 0x2 | 0x1 | 0x40
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x43)
        return True
    except (AttributeError, OSError):
        return False


def save_replays(rest: list) -> None:
    """Ask the game to save every RL game as a normal 0 A.D. replay (A26 RL interface: reset?saveReplay=1).

    The RL mode itself never leaves the loading screen, but its replay plays back with full graphics
    (pyrogenesis -replay-visual=<folder>). Only the reset request changes; the fight is the same.
    """
    client = rest[rest.index("--client") + 1]
    sys.path.insert(0, client)
    import zero_ad

    real_reset = zero_ad.ZeroAD.reset

    def reset(self, config="", save_replay=False, player_id=1):
        return real_reset(self, config, True, player_id)

    zero_ad.ZeroAD.reset = reset


def pace_steps(rest: list, step_s: float) -> None:
    """Make each RL step take its real game time, so a filmed fight plays at normal speed.

    The RL interface runs the fight as fast as it can (99 s of game in ~20 s on the PC). Only the wall-clock
    timing between calls changes; the actions and the simulation are the same, so the result must still match.
    """
    import time

    client = rest[rest.index("--client") + 1]
    sys.path.insert(0, client)
    import zero_ad

    real_step = zero_ad.ZeroAD.step
    last = [0.0]

    def step(self, *args, **kwargs):
        wait = last[0] + step_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        last[0] = time.monotonic()
        return real_step(self, *args, **kwargs)

    zero_ad.ZeroAD.step = step


def load_harness():
    """The frozen fight harness as a module (refuses a changed file)."""
    sha = harness_sha()
    if not sha.startswith(FROZEN):
        raise SystemExit(
            f"zad_fight.py is {sha[:16]}, not the frozen {FROZEN}: refusing to run"
        )
    spec = importlib.util.spec_from_file_location("zad_fight", HARNESS)
    zad = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(zad)
    return zad


def main(argv=None) -> int:
    return run(None, argv)


def run(zad, argv=None, rest_extra=None) -> int:
    """Run the harness with this wrapper's options (argv) and the harness's own arguments (the rest)."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], add_help=False)
    ap.add_argument("--pyrogenesis", required=True)
    ap.add_argument("--film", action="store_true")
    ap.add_argument(
        "--save-replay",
        action="store_true",
        help="save each RL game as a 0 A.D. replay",
    )
    ap.add_argument(
        "--realtime", action="store_true", help="one RL step per 0.2 s of wall time"
    )
    ap.add_argument("--video", default="")
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--fps", type=int, default=30)
    a, rest = ap.parse_known_args(argv)
    rest = [*rest, *(rest_extra or [])]
    zad = zad or load_harness()

    real_popen = subprocess.Popen

    def popen(cmd, *args, **kwargs):
        return real_popen(
            game_cmd(list(cmd), a.pyrogenesis, a.size if a.film else None),
            *args,
            **kwargs,
        )

    zad.subprocess.Popen = popen
    if a.save_replay:
        save_replays(rest)
    if a.realtime:
        pace_steps(rest, getattr(zad, "STEP_S", 0.2))
    rec = None
    if a.film:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import sc2_live

        video = Path(a.video or "zad-fight.mp4")
        video.parent.mkdir(parents=True, exist_ok=True)

        class DesktopRecorder(sc2_live.WindowRecorder):
            """Waits for the window, keeps it on top, then records its measured drawing area of the desktop."""

            def _run(self) -> None:
                import time

                t0 = time.time()
                while not self._stop.is_set() and time.time() - t0 < self.wait_s:
                    if raise_window(self.title):
                        time.sleep(3)  # let the window settle at its windowed size
                        rect = client_rect(self.title)
                        if rect:
                            self.rect = rect
                            self.started_after_s = round(time.time() - t0, 1)
                            self.proc = subprocess.Popen(
                                desktop_cmd(rect, video, a.fps, a.size),
                                stdin=subprocess.PIPE,
                            )
                            return
                    time.sleep(0.25)

        rec = DesktopRecorder([], "0 A.D.")
        rec.start()
    try:
        return zad.main(rest)
    finally:
        zad.subprocess.Popen = real_popen
        if rec:
            rec.stop()
            print(
                f"recording started after {rec.started_after_s} s, area {getattr(rec, 'rect', None)}",
                flush=True,
            )


if __name__ == "__main__":
    raise SystemExit(main())
