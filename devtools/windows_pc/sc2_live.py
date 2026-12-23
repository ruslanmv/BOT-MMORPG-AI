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
    ap.add_argument("--out", required=True)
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

    events: list = []
    bot = demo.logged_bot(events)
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
        "game_seconds": round(bot.time, 1), "wall_seconds": round(time.time() - t0, 1), "recording_started_after_s": rec.started_after_s,
        "bot": "devtools/sc2/bots.py", "bot_sha256": sha, "game_version": plan["game_version"],
        "video": video.name, "fps": a.fps, "size": a.size,
        "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest() if video.exists() else None,
        "replay": f"{name}.SC2Replay", "events": f"{name}.events.jsonl",
        "rights": "official_ai_license: private until the owner reviews this item",
    }  # fmt: skip
    (out / f"{name}.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
