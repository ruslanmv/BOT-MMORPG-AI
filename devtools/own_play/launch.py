"""One place to record, check and train on the player's OWN play (used by the connector tool `own_play`; dev only).

  python devtools/own_play/launch.py record --title "<window title>" --game "<lesson name>" --minutes 10 --times 4
  python devtools/own_play/launch.py status | check --game "<lesson>" | train --game "<lesson>" | result

record: Windows asks the player once (needed when the game runs as administrator), then each part starts when the
player holds W in the game, with a beep at the start and the end. Nothing here ever presses a key in a game.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def name_ok(text: str) -> str:
    """Letters, digits, spaces and . _ - only: these words end up on a command line that runs as administrator."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,59}", text or ""):
        raise ValueError(
            "use only letters, digits, spaces and . _ - (at most 60) for the title and the lesson name"
        )
    return text


def folder(data: Path) -> Path:
    d = data / "own_play"
    d.mkdir(parents=True, exist_ok=True)
    return d


def recorder_args(
    title: str, game: str, minutes: float, times: int, data: Path, log: Path
) -> list:
    if not 0.5 <= minutes <= 30 or not 1 <= times <= 10:
        raise ValueError("minutes must be 0.5 to 30 and times 1 to 10")
    return [str(HERE / "record_play.py"), "--title", name_ok(title), "--game", name_ok(game), "--seconds",
            str(int(minutes * 60)), "--times", str(times), "--data", str(data), "--log", str(log)]  # fmt: skip


def lines(log: Path) -> list:
    if not log.exists():
        return []
    return [
        json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()
    ]


def alive(pid) -> bool:
    """One process only: `tasklist /v` of everything took over a minute while a game ran (2026-12-26)."""
    if not str(pid or "").isdigit():
        return False
    r = subprocess.run(["tasklist", "/fi", f"PID eq {pid}", "/nh", "/fo", "csv"], capture_output=True, text=True,
                       errors="replace", timeout=30)  # fmt: skip
    return f'"{pid}"' in r.stdout


def record(
    title: str, game: str, minutes: float, times: int, data: Path, python: str
) -> dict:
    if os.name != "nt":
        raise ValueError("recording works on the player's Windows PC only")
    log = folder(data) / "record.jsonl"
    args = subprocess.list2cmdline(recorder_args(title, game, minutes, times, data, log))  # fmt: skip
    # opened for appending by one recorder at a time: a second one would save the same play twice
    old = lines(log)
    if old and old[-1].get("phase") in ("waiting", "recording") and alive(old[0].get("pid")):  # fmt: skip
        raise ValueError("a recorder is already waiting or recording")
    log.write_text("", encoding="utf-8")
    ps = ("Start-Process -FilePath $env:OWN_PLAY_PY -ArgumentList $env:OWN_PLAY_ARGS -Verb RunAs"
          " -WindowStyle Hidden -ErrorAction Stop")  # fmt: skip
    env = {**os.environ, "OWN_PLAY_PY": python, "OWN_PLAY_ARGS": args}
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, env=env)  # fmt: skip
    if r.returncode:
        return {
            "started": False,
            "why": "the player did not say yes to Windows' question",
        }
    return {"started": True, "log": str(log), "player": "hold W in the game; a beep means it is recording"}  # fmt: skip


def train(game: str, data: Path, python: str) -> dict:
    """In the background: it is gentle, so it takes a while."""
    out = folder(data) / "train.txt"
    flags = 0x08000000 | 0x00004000 if os.name == "nt" else 0  # no window, below-normal priority  # fmt: skip
    with open(out, "w", encoding="utf-8") as f:
        p = subprocess.Popen([python, str(HERE / "own_play.py"), "train", "--data", str(data / "premium"), "--game",
                              name_ok(game)], stdout=f, stderr=f, creationflags=flags)  # fmt: skip
    return {"started": True, "pid": p.pid, "result": str(out)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["record", "status", "check", "train", "result"])
    ap.add_argument("--title", default="")
    ap.add_argument("--game", default="")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--times", type=int, default=1)
    ap.add_argument("--data", default=str(REPO / ".dev-data"))
    a = ap.parse_args(argv)
    data = Path(a.data)
    try:
        if a.what == "record":
            r = record(a.title, a.game, a.minutes, a.times, data, sys.executable)
        elif a.what == "status":
            r = {"log": lines(folder(data) / "record.jsonl")[-12:]}
        elif a.what == "train":
            r = train(a.game, data, sys.executable)
        elif a.what == "result":
            out = folder(data) / "train.txt"
            r = {
                "text": out.read_text(encoding="utf-8", errors="replace")[-6000:]
                if out.exists()
                else "no training yet"
            }
        else:
            sys.path.insert(0, str(HERE))
            import own_play

            r = own_play.check(data / "premium", name_ok(a.game))
    except ValueError as e:
        print(json.dumps({"error": str(e)}))
        return 1
    print(json.dumps(r, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
