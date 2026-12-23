"""StarCraft II on the owner's Windows PC: our frozen bot plays a NEW game in the real game window, recorded live.

Why not replays: our saved replays were made with the Linux AI package (StarCraft II 4.10) and a replay only plays in
the exact game version that made it, so on the PC's current game they will not open. Instead the frozen Skyfleet bot
(devtools/sc2/bots.py, checked by hash) plays a new demonstration game against Blizzard's built-in AI at normal speed
(realtime) while ffmpeg records the game window at 30 fps. Output per game:

    <name>.mp4                 the clean recording (no overlay)
    <name>.events.jsonl        snapshots every 10 game-seconds, first contact, losses, result (devtools/sc2/demo.py)
    <name>.SC2Replay           the native replay (plays in this game version)
    <name>.json                provenance (sc2-live-capture.v1): bot hash, game version folder, map, seed, result, fps

These are DEMONSTRATION games, never the frozen final test. StarCraft II is official_ai_license: nothing is published
before the owner reviews each item; big files go to the private handoff dataset only.

    set SC2PATH=E:\\StarCraft II
    .dev-data\\sims\\venv-sc2\\Scripts\\python devtools\\windows_pc\\sc2_live.py --map AcropolisLE --race Terran ^
        --difficulty Hard --seed 9101 --frozen fac31bd1 --out E:\\botmmo-footage\\sc2
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SC2_DIR = REPO / "devtools" / "sc2"
sys.path.insert(0, str(SC2_DIR))


def bot_sha() -> str:
    return hashlib.sha256((SC2_DIR / "bots.py").read_bytes()).hexdigest()


def game_version() -> str:
    root = os.environ.get("SC2PATH", r"C:\Program Files (x86)\StarCraft II")
    versions = sorted(
        Path(p).name for p in glob.glob(os.path.join(root, "Versions", "Base*"))
    )
    return versions[-1] if versions else "unknown"


def ffmpeg_cmd(out: Path, max_seconds: int, fps: int, size: str) -> list:
    # gdigrab records one window by its title (Windows only); no overlay, no input to the game
    return ["ffmpeg", "-loglevel", "error", "-y", "-f", "gdigrab", "-framerate", str(fps), "-i", "title=StarCraft II",
            "-t", str(max_seconds), "-vf", f"scale={size.replace('x', ':')}", "-c:v", "libx264", "-crf", "20",
            "-pix_fmt", "yuv420p", str(out)]  # fmt: skip


def fit_window(size: str, screen: tuple | None = None) -> str:
    """The largest window with the video's shape that fits the screen (in the game's own, unscaled pixels).

    A window bigger than the logical screen is not filled: with 125 % display scaling (1536x960 logical) a
    1920x1080 window showed the game in 1508x980 and white beside it (owner's PC, 2026-12-23).
    """
    w, h = (int(x) for x in size.lower().split("x"))
    if screen is None:
        try:
            import ctypes

            # this process is not DPI-aware, so these are logical pixels, like the game's
            m = ctypes.windll.user32.GetSystemMetrics
            screen = (m(0), m(1))
        except (AttributeError, OSError):
            return f"{w}x{h}"
    # room for the window border, title bar and taskbar (a 1536-wide window clipped the HUD)
    sw, sh = screen[0] - 32, screen[1] - 96
    k = min(1.0, sw / w, sh / h)
    fw, fh = int(w * k) // 2 * 2, int(h * k) // 2 * 2
    return f"{fw}x{fh}"


def set_window_size(size: str) -> tuple:
    """Open the game window at a fixed size with the video's shape, so the picture is never stretched.

    First PC run (2026-12-23): run_game() gives SC2Process no resolution, so the window opened at 1024x768 (4:3)
    and every 1280x720 / 1920x1080 recording was upscaled and stretched to 16:9. burnysc2's SC2Process takes a
    resolution (-windowwidth/-windowheight); run_game() does not pass one, so it is set as the default here.
    """
    import sc2.sc2process as proc

    w, h = (int(x) for x in size.lower().split("x"))
    original = proc.SC2Process.__init__
    if getattr(original, "_botmmo_size", None) == (w, h):
        return (w, h)
    base = getattr(original, "_botmmo_original", original)

    def init(self, *args, resolution=None, **kwargs):
        base(self, *args, resolution=resolution or (w, h), **kwargs)

    init._botmmo_size, init._botmmo_original = (w, h), base
    proc.SC2Process.__init__ = init
    return (w, h)


def title_owners(title: str) -> list:
    """Program names of the visible windows with exactly this title (Windows; [] elsewhere).

    Owner's PC, 2026-12-23: a leftover Blizzard crash reporter (BlizzardError.exe) also had the title "StarCraft II",
    and the recorder filmed its dialog for a whole game. Only SC2_x64.exe may own the filmed window.
    """
    try:
        import ctypes
        from ctypes import wintypes

        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        names = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            n = u.GetWindowTextLengthW(h)
            if n and u.IsWindowVisible(h):
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, buf, n + 1)
                if buf.value == title:
                    pid = wintypes.DWORD()
                    u.GetWindowThreadProcessId(h, ctypes.byref(pid))
                    hp = k.OpenProcess(
                        0x1000, False, pid.value
                    )  # PROCESS_QUERY_LIMITED_INFORMATION
                    path = ctypes.create_unicode_buffer(520)
                    size = wintypes.DWORD(520)
                    ok = hp and k.QueryFullProcessImageNameW(
                        hp, 0, path, ctypes.byref(size)
                    )
                    if hp:
                        k.CloseHandle(hp)
                    names.append(Path(path.value).name if ok else "?")
            return True

        u.EnumWindows(cb, 0)
        return names
    except (AttributeError, OSError):
        return []


def find_window(title: str) -> bool:
    """True when a top-level window with exactly this title exists (Windows; False elsewhere)."""
    try:
        import ctypes

        return bool(ctypes.windll.user32.FindWindowW(None, title))
    except (AttributeError, OSError):
        return False


class WindowRecorder:
    """Start ffmpeg only once the game window exists, and stop it so the mp4 is finalized.

    First PC run (2026-12-23): ffmpeg started before StarCraft II opened its window and quit at once
    ("Can't find window 'StarCraft II'"), so the game played unrecorded; and terminate() on Windows
    kills ffmpeg before it writes the mp4 index. Now a thread waits for the window, and stop() sends
    'q' on stdin, ffmpeg's normal way to finish the file.
    """

    def __init__(self, cmd: list, title: str, wait_s: float = 180, finder=find_window):
        import threading

        self.cmd, self.title, self.wait_s, self.finder = cmd, title, wait_s, finder
        self.proc = None
        self.started_after_s = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _run(self) -> None:
        t0 = time.time()
        while not self._stop.is_set() and time.time() - t0 < self.wait_s:
            if self.finder(self.title):
                self.started_after_s = round(time.time() - t0, 1)
                self.proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE)
                return
            time.sleep(0.25)

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        if self.proc is None or self.proc.poll() is not None:
            return
        try:
            self.proc.communicate(b"q", timeout=30)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            self.proc.kill()


CAMERA_EVERY = 3.0  # game seconds between camera moves
FIGHT_RADIUS = 15.0


HOLD_S = 8.0  # a view is kept at least this long (no flip-flopping), except that a new fight always wins


def camera_choice(
    army: list, enemies: list, base, current: str | None = None, held_s: float = 1e9
) -> tuple:
    """Where the camera should look (pure, tested): a fight if our army is near enemies, else our army when it is
    out on the map, else our main base. Points are (x, y) tuples; returns (point, reason).
    current / held_s: the view shown now and for how long; a non-fight view is kept until HOLD_S has passed, and the
    army view is entered beyond 20 tiles from home but left only within 14 (so the camera does not jitter)."""

    def dist(a, b):
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5

    def center(pts):
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

    if army:
        fight = [e for e in enemies if any(dist(e, u) < FIGHT_RADIUS for u in army)]
        if fight:
            return center(
                fight
                + [u for u in army if any(dist(u, e) < FIGHT_RADIUS for e in fight)]
            ), "fight"
        c = center(army)
        away = base is None or dist(c, base) > (14 if current == "army" else 20)
        if away and len(army) >= 3:
            return c, "army"
        if current == "army" and held_s < HOLD_S:
            return c, "army"  # keep following the army a little longer
    if current == "fight" and held_s < HOLD_S and army:
        return center(army), "fight"  # the fight just ended: stay on our army a moment
    return base, "base"


def with_camera(bot, events: list | None = None):
    """Add camera moves to a bot for the recording. Only the observer camera moves; the bot's decisions are untouched
    (the frozen bots.py is not changed)."""
    from sc2.ids.unit_typeid import UnitTypeId as U
    from sc2.position import Point2

    base_cls = type(bot)

    class Filmed(base_cls):
        _cam_next = 0.0

        async def on_step(self, iteration):
            await super().on_step(iteration)
            if self.time < self._cam_next:
                return
            self._cam_next = self.time + CAMERA_EVERY
            army = [
                (u.position.x, u.position.y)
                for u in self.units
                if u.type_id not in (U.PROBE, U.OBSERVER)
            ]
            enemies = [
                (e.position.x, e.position.y)
                for e in self.enemy_units
                if not e.is_snapshot
            ]
            base = self.townhalls.first.position if self.townhalls else None
            cur = getattr(self, "_cam_why", None)
            held = self.time - getattr(self, "_cam_since", 0.0)
            point, why = camera_choice(
                army, enemies, (base.x, base.y) if base else None, cur, held
            )
            if why != cur:
                self._cam_since = self.time
            if events is not None and why != getattr(self, "_cam_why", None):
                # highlight log for the video: when the camera goes to a fight / the army / back home
                events.append({"t": round(self.time, 1), "kind": "camera", "why": why, "army": len(army),
                               "enemies_in_view": len(enemies) if why == "fight" else 0})  # fmt: skip
            self._cam_why = why
            if point is not None:
                await self.client.move_camera(Point2(point))

    bot.__class__ = Filmed
    return bot


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--map", required=True)
    ap.add_argument("--race", default="Terran", choices=["Terran", "Zerg", "Protoss"])
    ap.add_argument("--difficulty", default="Hard")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument(
        "--frozen",
        required=True,
        help="the bot's sha256 must start with this (refuse otherwise)",
    )
    ap.add_argument("--limit", type=int, default=1800, help="game seconds")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--size", default="1280x720")
    ap.add_argument(
        "--window",
        default="",
        help="game window WxH (default: the largest window with the --size shape that fits the screen)",
    )
    ap.add_argument("--out", required=True)
    ap.add_argument("--camera", choices=["follow", "base"], default="follow",
                    help="follow: the camera moves to fights / the army (recording only); base: never moves")  # fmt: skip
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="check everything, print the plan, play nothing",
    )
    a = ap.parse_args(argv)

    sha = bot_sha()
    if not sha.startswith(a.frozen):
        raise SystemExit(
            f"devtools/sc2/bots.py is {sha[:16]}, not the frozen {a.frozen}: refusing to play"
        )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    name = f"skyfleet-live-{a.map}-{a.race.lower()}-{a.difficulty.lower()}-s{a.seed}"
    video = out / f"{name}.mp4"
    plan = {
        "name": name,
        "bot_sha256": sha,
        "game_version": game_version(),
        "ffmpeg": ffmpeg_cmd(video, a.limit, a.fps, a.size),
    }
    if a.dry_run:
        print(json.dumps(plan))
        return 0

    from sc2 import maps
    from sc2.data import Difficulty, Race
    from sc2.main import run_game
    from sc2.player import Bot, Computer

    import demo

    window = a.window or fit_window(a.size)
    set_window_size(window)
    events: list = []
    bot = demo.logged_bot(events)
    if a.camera == "follow":
        bot = with_camera(bot, events)
    stray = [n for n in title_owners("StarCraft II") if n.lower() != "sc2_x64.exe"]
    if stray:
        raise SystemExit(
            f"another window is titled 'StarCraft II' ({', '.join(stray)}): close it first, "
            "or the recording would show it instead of the game"
        )
    rec = WindowRecorder(plan["ffmpeg"], "StarCraft II")
    rec.start()
    t0 = time.time()
    try:
        result = run_game(
            maps.get(a.map),
            [
                Bot(Race.Protoss, bot),
                Computer(getattr(Race, a.race), getattr(Difficulty, a.difficulty)),
            ],
            realtime=True,  # normal speed, so the recording is watchable
            game_time_limit=a.limit,
            random_seed=a.seed,
            save_replay_as=str(out / f"{name}.SC2Replay"),
        )
    finally:
        rec.stop()
    res = str(result).split(".")[-1]
    events.append({"t": round(bot.time, 1), "kind": "result", "result": res})
    (out / f"{name}.events.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in events)
    )
    meta = {
        "schema": "sc2-live-capture.v1",
        "label": "demonstration game (not the frozen final evaluation)",
        "what": "our frozen bot playing a new game in the real StarCraft II window on the owner's PC, screen-recorded; no overlay",
        "map": a.map, "enemy_race": a.race, "difficulty": a.difficulty, "seed": a.seed, "result": res,
        "game_seconds": round(bot.time, 1), "wall_seconds": round(time.time() - t0, 1), "recording_started_after_s": rec.started_after_s, "game_window": window,
        "bot": "devtools/sc2/bots.py", "bot_sha256": sha, "game_version": plan["game_version"],
        "video": video.name, "fps": a.fps, "size": a.size,
        "camera": "follows fights and the army every 3 game-s (observer camera only; decisions untouched)" if a.camera == "follow" else "fixed on the base",
        "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest() if video.exists() else None,
        "replay": f"{name}.SC2Replay", "events": f"{name}.events.jsonl",
        "rights": "official_ai_license: private until the owner reviews this item",
    }  # fmt: skip
    (out / f"{name}.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
