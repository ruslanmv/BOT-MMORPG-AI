"""Armagetron Advanced recorder for the model factory (dev only; game: GPL-2.0, from apt).

Runs the real game under Xvfb with AI cycles only (our player spectates) and reads the game's own
ladder log from stdout (CONSOLE_LADDER_LOG). On every GAME_TIME line it grabs the screen, and the
label comes from the game itself, the time since the round started:

  phase: early (< 4 s) | mid (4-12 s) | late (>= 12 s, the arena fills with light walls)

Frames after ROUND_WINNER and before the next round are skipped. Each session is a new set of
rounds; train and fresh-test use separate sessions (and a different AI count for the test).

  python3 devtools/sim_games/armagetron_run.py frames --sessions 4 --seconds 150 --ais 6 --display :91 --out RUN
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path


def phase(t: float) -> str:
    return "early" if t < 4 else "mid" if t < 12 else "late"


def grab(display: str, path: Path) -> bool:
    raw = path.with_suffix(".full.png")
    r = subprocess.run(
        ["import", "-display", display, "-window", "root", str(raw)],
        capture_output=True,
    )
    if r.returncode or not raw.exists():
        return False
    from PIL import Image

    Image.open(raw).convert("RGB").resize((320, 180)).save(path)
    raw.unlink()
    return True


def session(a, idx: int, out: Path, tf, counts: dict, n0: int) -> int:
    work = Path(tempfile.mkdtemp(prefix="aa-"))
    (work / "cfg").mkdir()
    (work / "var").mkdir()
    (work / "cfg" / "autoexec.cfg").write_text(
        "CONSOLE_LADDER_LOG 1\nLADDERLOG_WRITE_ALL 1\nLADDERLOG_WRITE_GAME_TIME 1\n"
        f"LADDERLOG_GAME_TIME_INTERVAL {a.interval}\nSP_NUM_AIS {a.ais}\nSP_AI_IQ {a.iq}\n"
        "SPECTATOR_MODE_1 1\nSP_FINISH_TYPE 2\nSP_LIMIT_ROUNDS 1000\n"
    )
    env = dict(os.environ, DISPLAY=a.display)
    p = subprocess.Popen(["/usr/games/armagetronad", "--userconfigdir", str(work / "cfg"), "--vardir", str(work / "var")],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)  # fmt: skip

    def keys():  # language -> first setup -> welcome: the first-run local game starts by itself
        for _ in range(3):
            time.sleep(4)
            subprocess.run(["xdotool", "key", "Return"], env=env)

    threading.Thread(target=keys, daemon=True).start()
    n, rnd, live, t_end = n0, 0, False, time.monotonic() + a.seconds + 15
    try:
        for line in p.stdout:
            if time.monotonic() > t_end:
                break
            parts = line.replace("[L]", "").split()
            if not parts:
                continue
            if parts[0] == "NEW_ROUND":
                rnd, live = rnd + 1, True
            elif parts[0] == "ROUND_WINNER":
                live = False
            elif parts[0] == "GAME_TIME" and live and rnd > 0:
                t = float(parts[1])
                if t < 0:
                    continue
                name = f"frame_{n:05d}.png"
                if grab(a.display, out / name):
                    row = {"frame": name, "episode": f"s{a.seed + idx}r{rnd}", "session": a.seed + idx,
                           "round": rnd, "game_time": round(t, 2), "scene": phase(t), "ais": a.ais}  # fmt: skip
                    tf.write(json.dumps(row) + "\n")
                    tf.flush()
                    counts[row["scene"]] = counts.get(row["scene"], 0) + 1
                    n += 1
    finally:
        p.kill()
        p.wait()
        shutil.rmtree(work, ignore_errors=True)
    return n


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--sessions", type=int, default=4)
    p.add_argument("--seconds", type=int, default=150)
    p.add_argument("--ais", type=int, default=6)
    p.add_argument("--iq", type=int, default=60)
    p.add_argument("--interval", type=float, default=0.5)
    p.add_argument(
        "--seed", type=int, default=1, help="session id base (bookkeeping only)"
    )
    p.add_argument("--display", default=":91")
    p.add_argument("--out", default=".dev-data/sims/runs/armagetron")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0, n, counts = time.monotonic(), 0, {}
    with open(out / "truth.jsonl", "w") as tf:
        for i in range(a.sessions):
            n = session(a, i, out, tf, counts, n)
    s = {"simulator": "armagetron", "frames": n, "sessions": a.sessions, "ais": a.ais, "scenes": counts,
         "seconds": round(time.monotonic() - t0, 1), "out": str(out)}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    print(json.dumps(s))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
