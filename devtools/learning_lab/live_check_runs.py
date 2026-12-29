"""Fresh Genshin runs for the real test of the wall models (the owner, 2026-12-29: "do the real test on Genshin to verify your findings").
The explorer explores as usual with its safety rules (no fights, items on); the new models only WATCH: nothing steers with them.
Each run is filmed (game window only, private, F:) and its notes kept, so every model can afterwards be scored on runs no model saw.
Only with the owner at the PC.

    python devtools/learning_lab/live_check_runs.py --explorer C:/workspace/wt-outdoor --runs 4 --seconds 300 --videos F:/botmmo-recordings/genshin-videos
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--explorer",
        type=Path,
        required=True,
        help="the checkout whose connector and explorer are used",
    )
    ap.add_argument("--runs", type=int, default=4)
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--videos", type=Path, required=True)
    ap.add_argument(
        "--known-place",
        action="store_true",
        help="first teleport to a quiet place she already knows (a SEEN area)",
    )
    ap.add_argument(
        "--no-teleport",
        action="store_true",
        help="the explorer stays in the area (no jumps out of it)",
    )
    a = ap.parse_args(argv)
    root = a.explorer
    sys.path[:0] = [str(root / "devtools" / d) for d in ("pc_control", "outdoor_map")]
    import calibrate
    import cv2
    import explore_live as e
    import host

    spec = importlib.util.spec_from_file_location(
        "srv", root / "devtools" / "claude_connector" / "server.py"
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    cal = calibrate.Calibration.load(
        root / ".dev-data" / "game_sessions" / "calibration.json"
    )
    shot = root / ".dev-data" / "genshin_map" / "live.png"

    def health():
        host.send("screenshot", out=str(shot), width=1920)
        return e.health(cv2.imread(str(shot)), cal)

    a.videos.mkdir(parents=True, exist_ok=True)
    if (
        a.known_place
    ):  # an area the models were trained on, to compare with the fresh areas
        import teleport as tpm

        icons = tpm.load_icons(root / ".dev-data" / "game_sessions" / "map_icons")
        host.send("screenshot", out=str(shot), width=1920)
        hud = e.Hud(e.Hud.corner(cv2.imread(str(shot))))

        def pic():
            host.send("screenshot", out=str(shot), width=1920)
            return cv2.imread(str(shot))

        r = tpm.go(host.send, pic, icons, tpm.Areas(root / ".dev-data" / "game_sessions" / "memory" / "area.json"), lambda im: hud.score(im) >= 0.55, time.sleep, known=True)  # fmt: skip
        print(
            json.dumps(
                {"known_place": {k: r.get(k) for k in ("ok", "why", "walking")}}
            ),
            flush=True,
        )
        if not r.get("walking", True):
            return 1
    done = []
    for k in range(1, a.runs + 1):
        hp = health()
        if hp is not None and hp < 0.5:  # heal with Barbara (slot 4), then Keqing again
            for key, wait in (("4", 1.4), ("e", 1.4), ("q", 1.4), ("1", 12)):
                host.send("key", name=key, why="live check: heal before the next run")
                time.sleep(wait)
            hp = health()
            if hp is None or hp < 0.5:
                print(
                    json.dumps({"stop": "health stays low", "health": hp}), flush=True
                )
                break
        j = m.t_game_explore({"seconds": a.seconds, "mode": "walk", "play_mode": "exploration", "healer_slot": 4, "teleport": not a.no_teleport,
                              "quiet_places": True, "items": True, "pictures": True, "watch_foes": True, "meetings": True})  # fmt: skip
        rec = subprocess.Popen([sys.executable, str(root / "devtools" / "windows_pc" / "game_record.py"), "--title", "x", "--exe", "GenshinImpact.exe",
                                "--seconds", str(a.seconds + 5), "--out", str(a.videos / f"{j['job']}.mp4"), "--size", "1920x1080", "--fps", "30"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        while True:
            time.sleep(15)
            r = m.t_game_job({"job": j["job"]})
            if not r["running"]:
                break
        try:
            rec.wait(timeout=30)
        except subprocess.TimeoutExpired:
            rec.kill()
        end = r.get("end") or {}
        row = {"run": k, "job": j["job"], "stopped": str(end.get("stopped"))[:80], "new_squares": end.get("new_squares_this_run"),
               "recoveries": end.get("recoveries"), "health_start": hp}  # fmt: skip
        done.append(row)
        print(json.dumps(row), flush=True)
        if "fallen" in row["stopped"] or "error" in row["stopped"]:
            break
        time.sleep(5)
    host.send("drive", keys=[], seconds=0.1)
    print(json.dumps({"runs": done}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
