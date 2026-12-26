"""One place to record, check and train on the player's OWN play (used by the connector tool `own_play`; dev only).

  python devtools/own_play/launch.py record --title "<window title>" --game "<lesson name>" --minutes 10 --times 4
  python devtools/own_play/launch.py lesson --exe "<game.exe>" --title "<window title>" --game "<lesson name>" --times 3
  python devtools/own_play/launch.py status | check --game "<lesson>" | train --game "<lesson>" | result

lesson: the whole chain from one request. It opens the game, waits for the player to walk from A to B, records pictures,
keys, mouse and a video, checks every recording, and when there is enough play and the game is closed it trains the model
and writes a plain report. What it cannot do is play: the walk is the player's.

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
import time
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


def exe_ok(path: str) -> str:
    """An existing program with a plain path: it is started by a process that runs as administrator."""
    p = Path(path)
    if not re.fullmatch(r"[A-Za-z]:[\\/][A-Za-z0-9 ._()\\/-]+\.exe", path) or ".." in p.parts or not p.is_file():  # fmt: skip
        raise ValueError(f"not a program on this PC: {path}")
    return str(p)


def recorder_args(
    title: str,
    game: str,
    minutes: float,
    times: int,
    data: Path,
    log: Path,
    exe: str = "",
    video: str = "",
) -> list:
    if not 0.5 <= minutes <= 30 or not 1 <= times <= 10:
        raise ValueError("minutes must be 0.5 to 30 and times 1 to 10")
    return [str(HERE / "record_play.py"), "--title", name_ok(title), "--game", name_ok(game), "--seconds",
            str(int(minutes * 60)), "--times", str(times), "--data", str(data), "--log", str(log),
            *(["--open", exe_ok(exe)] if exe else []), *(["--video", video] if exe and video else [])]  # fmt: skip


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
    title: str,
    game: str,
    minutes: float,
    times: int,
    data: Path,
    python: str,
    exe: str = "",
    video: str = "",
) -> dict:
    if os.name != "nt":
        raise ValueError("recording works on the player's Windows PC only")
    log = folder(data) / "record.jsonl"
    args = subprocess.list2cmdline(recorder_args(title, game, minutes, times, data, log, exe, video))  # fmt: skip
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


def report(game: str, c: dict, result: dict | None, videos: list, why: str = "") -> str:
    """What happened, in plain words, for the player."""
    t = [f"# {game}", "", f"- Useful play: {c['good_minutes']} minutes in {len(c['good_ids'])} good recording(s)"]  # fmt: skip
    for r in c["recordings"]:
        t.append(f"- {r['id']}: {r['useful_minutes']} of {r['minutes']} minutes useful. "
                 + ("; ".join(r["problems"] + r.get("notes", [])) or "No problems."))  # fmt: skip
    t += [f"- Video: {v}" for v in videos]
    if result is None:
        t.append(f"- **No model yet.** {why}")
    else:
        t.append("- **Model trained: " + ("passed" if result["passed"] else "did not pass") + "** its test on play it never saw.")  # fmt: skip
        t.append(f"- Folder: {result['folder']}")
        t.append("- The test shows how well it predicts the player's next move. It does not show that it can walk the way by itself.")  # fmt: skip
    return "\n".join(t) + "\n"


def finish_lesson(game: str, exe: str, data: Path, python: str, hours: float = 4, sleep=time.sleep) -> Path:  # fmt: skip
    """After the recordings: check, wait until the game is closed (the PC stays cool), train, report."""
    sys.path.insert(0, str(HERE))
    import own_play
    import record_play

    log, end = folder(data) / "record.jsonl", time.time() + hours * 3600
    out = folder(data) / (game.replace(" ", "-") + "-report.md")

    def ended() -> bool:
        return any(str(x.get("phase", "")).startswith(("finished", "gave up", "error")) for x in lines(log))  # fmt: skip

    while not ended() and time.time() < end:
        sleep(5)
    videos = [x["video"] for x in lines(log) if x.get("saved")]
    c = own_play.check(data / "premium", game)
    if not c["ready_to_train"]:
        why = (f"{c['still_needed_minutes']} more useful minutes are needed, in at least 3 recordings."
               " Run the lesson again: earlier walks count.")  # fmt: skip
        out.write_text(report(game, c, None, videos, why), encoding="utf-8")
        return out
    while record_play.running(Path(exe).name) and time.time() < end:
        sleep(20)
    if record_play.running(Path(exe).name):
        out.write_text(report(game, c, None, videos, "Close the game, then train."), encoding="utf-8")  # fmt: skip
        return out
    r = subprocess.run([python, str(HERE / "own_play.py"), "train", "--data", str(data / "premium"), "--game", game],
                       capture_output=True, text=True)  # fmt: skip
    (folder(data) / "train.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
    result = None
    if r.returncode == 0:
        result = json.loads(r.stdout[r.stdout.rindex("\n{\n") :])
    out.write_text(report(game, c, result, videos, "Training stopped: " + r.stderr[-300:]), encoding="utf-8")  # fmt: skip
    return out


def lesson(a, data: Path) -> dict:
    exe = exe_ok(a.exe)
    r = record(a.title, a.game, a.minutes, a.times, data, sys.executable, exe, str(folder(data) / "videos"))  # fmt: skip
    if not r["started"]:
        return r
    flags = 0x08000000 | 0x00004000  # no window, below-normal priority
    p = subprocess.Popen([sys.executable, str(HERE / "launch.py"), "finish", "--exe", exe, "--game", name_ok(a.game),
                          "--data", str(data)], creationflags=flags, stdout=subprocess.DEVNULL,
                         stderr=open(folder(data) / "finish.txt", "w", encoding="utf-8"))  # fmt: skip
    return {**r, "then": "checks, trains and reports by itself", "pid": p.pid,
            "report": str(folder(data) / (a.game.replace(" ", "-") + "-report.md"))}  # fmt: skip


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
    ap.add_argument("what", choices=["lesson", "finish", "record", "status", "check", "train", "result"])  # fmt: skip
    ap.add_argument("--title", default="")
    ap.add_argument("--exe", default="", help="the game's program (lesson)")
    ap.add_argument("--game", default="")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--times", type=int, default=1)
    ap.add_argument("--data", default=str(REPO / ".dev-data"))
    a = ap.parse_args(argv)
    data = Path(a.data)
    try:
        if a.what == "lesson":
            r = lesson(a, data)
        elif a.what == "finish":
            r = {"report": str(finish_lesson(name_ok(a.game), exe_ok(a.exe), data, sys.executable))}  # fmt: skip
        elif a.what == "record":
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
