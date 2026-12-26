"""Start the app's own recorder ("I'm the teacher") without its window: the player only plays (development only).

  python devtools/own_play/record_play.py --title "<game window title>" --game "<name>" --seconds 60 --data <app data>

It waits until the game's window is in front AND the player holds W for a second, beeps, records, beeps again.
The same recorder, format and folder as the app. A game that runs as administrator hides its keys from normal
programs, so this must then run as administrator too: the player says yes to Windows' own question.
It reads the picture, keys and mouse of that window only. It never presses a key or moves the mouse.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def walking() -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(0x57) & 0x8000)  # W


def wait_for_player(front, title: str, held=walking, patience_s: float = 1800,
                    clock=time.monotonic, sleep=time.sleep) -> bool:  # fmt: skip
    """True once the game is in front and W was held for a second without a break."""
    end, since = clock() + patience_s, None
    while clock() < end:
        w = front()
        if w is not None and w.title.strip().lower() == title.strip().lower() and held():  # fmt: skip
            since = clock() if since is None else since
            if clock() - since >= 1.0:
                return True
        else:
            since = None
        sleep(0.05)
    return False


def running(exe: str) -> bool:
    r = subprocess.run(["tasklist", "/fi", f"IMAGENAME eq {exe}", "/nh", "/fo", "csv"], capture_output=True, text=True,
                       errors="replace", timeout=30)  # fmt: skip
    return f'"{exe.lower()}"' in r.stdout.lower()


def film(folder: str, exe: str, seconds: float, name: str):
    """The game window alone as an mp4 (sound off), next to the training pictures. None when it could not start."""
    tool = Path(__file__).resolve().parents[1] / "windows_pc" / "game_record.py"
    Path(folder).mkdir(parents=True, exist_ok=True)
    out = Path(folder) / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
    try:
        p = subprocess.Popen([sys.executable, str(tool), "--title", exe, "--exe", exe, "--seconds", str(int(seconds)),
                              "--wait", "20", "--out", str(out)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=0x08000000)  # fmt: skip
        return p, out
    except OSError:
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--title", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--data", required=True, help="the app's data folder")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--times", type=int, default=1, help="recordings, one after another, each starts with W")  # fmt: skip
    ap.add_argument("--open", default=None, help="the game's program: started when it is not running yet")  # fmt: skip
    ap.add_argument("--video", default=None, help="also film the game window into this folder (needs --open)")  # fmt: skip
    ap.add_argument("--log", default=None)
    ap.add_argument("--code", default=None, help="use this checkout's src")
    a = ap.parse_args(argv)
    root = Path(a.code) if a.code else Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "src"))
    from bot_mmorpg.plugins.gameplay import game_window, teach_play

    def say(**kw) -> None:
        line = json.dumps({"t": time.strftime("%H:%M:%S"), **kw})
        if a.log:
            with open(a.log, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        else:
            print(line, flush=True)

    try:
        teacher = teach_play.TeachPlay(Path(a.data), countdown_s=0)
        say(phase="waiting", pid=os.getpid(), admin=bool(ctypes.windll.shell32.IsUserAnAdmin()))  # fmt: skip
        good = 0
        exe = Path(a.open).name if a.open else ""
        if a.open and not running(exe):
            subprocess.Popen([a.open], cwd=str(Path(a.open).parent))
            say(phase="waiting", opened=exe)
        for n in range(1, a.times + 1):
            if not wait_for_player(game_window.front, a.title):
                say(phase="gave up: nobody walked in the game for 30 minutes")
                break
            teacher.start_record_me(a.game, a.seconds, "balanced", "mmorpg")
            v = film(a.video, exe, a.seconds, a.game.replace(" ", "-")) if a.video and exe else None  # fmt: skip
            say(phase="recording", n=n, of=a.times)
            while teacher.busy():
                time.sleep(1)
            s = teacher.status()
            say(n=n, **{k: s.get(k) for k in ("phase", "error", "frames", "dataset_id", "keys", "window")})  # fmt: skip
            good += s.get("phase") == "recorded"
            if v is not None:
                try:
                    v[0].wait(60)
                except (
                    subprocess.TimeoutExpired
                ):  # play was paused or cut short: the film ends by itself
                    pass
                say(video=str(v[1]), saved=v[1].exists())
        say(phase="finished", good=good, of=a.times)
        return 0 if good == a.times else 1
    except Exception as e:  # noqa: BLE001 - it runs without a window: the log is the only place to see a fault
        say(phase="error", error=f"{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
