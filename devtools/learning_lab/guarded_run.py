"""One live exploration run with a survival guard (owner at the PC, 2026-12-29: "don't let the characters die").
The explorer plays as usual (fight on as far as its own checks allow, healer, items, teleport). The guard watches every ~2.5 s:
health under 35 % twice in a row, or health falling while red enemy arrows stay on screen -> it ends the explorer (its own child
process, by id), shields, faces away from the arrow, sprints, teleports to a known quiet place and heals. Every step is logged.

    python devtools/learning_lab/guarded_run.py --explorer C:/workspace/wt-outdoor --seconds 300 --videos F:/botmmo-recordings/genshin-videos
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--explorer", type=Path, required=True)
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--videos", type=Path, required=True)
    ap.add_argument("--low", type=float, default=0.35)
    ap.add_argument(
        "--stand-slot",
        type=int,
        help="fight back with this slot (stand-and-fight survival)",
    )
    ap.add_argument("--fighter-level", type=int)
    ap.add_argument(
        "--any-places",
        action="store_true",
        help="teleports on, but to any waypoint (not only quiet ones): to meet enemies",
    )
    ap.add_argument(
        "--play-mode",
        default="exploration",
        choices=["exploration", "farming", "berserker", "levelup"],
    )
    ap.add_argument(
        "--known-start",
        action="store_true",
        help="after the restore, teleport to a known (seen) waypoint before the run",
    )
    ap.add_argument(
        "--roam",
        action="store_true",
        help="no teleports to quiet places: stay where enemies are (fight drill)",
    )
    ap.add_argument(
        "--restore",
        action="store_true",
        help="whole team to full health (restore_team.py) before the run",
    )
    a = ap.parse_args(argv)
    root = a.explorer
    sys.path[:0] = [
        str(root / "devtools" / d) for d in ("pc_control", "outdoor_map")
    ] + [str(HERE.parent / "survival")]
    import calibrate
    import cv2
    import explore_live as e
    import host
    import red_arrows as ra
    import teleport as tpm

    spec = importlib.util.spec_from_file_location(
        "srv", root / "devtools" / "claude_connector" / "server.py"
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    cal = calibrate.Calibration.load(
        root / ".dev-data" / "game_sessions" / "calibration.json"
    )
    shot = root / ".dev-data" / "genshin_map" / "guard.png"

    def pic():
        host.send("screenshot", out=str(shot), width=1920)
        return cv2.imread(str(shot))

    def say(**k):
        print(json.dumps({"t": round(time.time() - t0, 1), **k}), flush=True)

    def pid_of(job: str):
        out = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object {{ $_.CommandLine -match '{job}' }}).ProcessId"],
                             capture_output=True, text=True).stdout.split()  # fmt: skip
        return [int(p) for p in out if p.isdigit()]

    def rescue(why: str, arrows: list):
        say(rescue=why)
        for p in pid_of(job):
            subprocess.run(
                ["taskkill", "/PID", str(p), "/T", "/F"], capture_output=True
            )
        host.send("drive", keys=[], seconds=0.1, why="guard: release keys")
        for k, w in (("3", 0.9), ("e", 0.4)):
            host.send("key", name=k, why="guard: Noelle shield")
            time.sleep(w)
        near = ra.nearest(arrows)
        if near is not None:
            host.send(
                "mouse",
                dx=int(((near + 360) % 360 - 180) * 11.5),
                dy=0,
                why="guard: face away from the enemies",
            )
            time.sleep(0.4)
        host.send("drive", keys=["w", "shift"], seconds=3.0, why="guard: sprint away")
        icons = tpm.load_icons(root / ".dev-data" / "game_sessions" / "map_icons")
        hud = e.Hud(e.Hud.corner(pic()))
        r = tpm.go(host.send, pic, icons, tpm.Areas(root / ".dev-data" / "game_sessions" / "memory" / "area.json"), lambda x: hud.score(x) >= 0.55, time.sleep, known=True)  # fmt: skip
        for k, w in (("4", 1.3), ("e", 1.2), ("q", 1.6), ("3", 1.0)):
            host.send("key", name=k, why="guard: Barbara heals the team")
            time.sleep(w)
        say(teleport=r.get("why"), health_after=e.health(pic(), cal))

    a.videos.mkdir(
        parents=True, exist_ok=True
    )  # BEFORE the explorer starts: a missing drive must stop the run, not leave it unguarded
    if a.restore:
        r = subprocess.run(
            [sys.executable, str(HERE / "restore_team.py"), "--explorer", str(root)],
            capture_output=True,
            text=True,
        )
        print(
            r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:],
            flush=True,
        )
        if r.returncode:
            print(json.dumps({"stop": "team not at full health: no test"}), flush=True)
            return 1
    if a.known_start:
        icons0 = tpm.load_icons(root / ".dev-data" / "game_sessions" / "map_icons")
        hud0 = e.Hud(e.Hud.corner(pic()))
        r0 = tpm.go(host.send, pic, icons0, tpm.Areas(root / ".dev-data" / "game_sessions" / "memory" / "area.json"), lambda x: hud0.score(x) >= 0.55, time.sleep, known=True)  # fmt: skip
        print(
            json.dumps({"known_start": r0.get("why"), "walking": r0.get("walking")}),
            flush=True,
        )
        if not r0.get("walking", True):
            return 1
    t0 = time.time()
    job = m.t_game_explore({"seconds": a.seconds, "mode": "walk", "play_mode": a.play_mode, "healer_slot": 4, "teleport": a.any_places or not a.roam,
                            "quiet_places": not (a.roam or a.any_places), "items": True, "pictures": True, "watch_foes": True, "meetings": True, "fight": True,
                            **({"stand_slot": a.stand_slot, "fighter_level": a.fighter_level} if a.stand_slot else {})})["job"]  # fmt: skip
    say(job=job)
    rec = subprocess.Popen([sys.executable, str(root / "devtools" / "windows_pc" / "game_record.py"), "--title", "x", "--exe", "GenshinImpact.exe",
                            "--seconds", str(a.seconds + 10), "--out", str(a.videos / f"{job}.mp4"), "--size", "1920x1080", "--fps", "30"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
    low, last_hp, rescued, lowest = 0, None, None, 1.0
    while m.t_game_job({"job": job})["running"]:
        time.sleep(2.5)
        im = pic()
        hp, arr = e.health(im, cal), ra.arrows(im)
        if hp is not None:
            lowest = min(lowest, hp)
        low = low + 1 if hp is not None and hp < a.low else 0
        falling = (
            not a.stand_slot
            and hp is not None
            and last_hp is not None
            and hp < last_hp - 0.08
            and arr
        )  # stand mode fights instead
        if low >= 2 or falling:
            rescued = (
                "health under limit"
                if low >= 2
                else "health falling with enemy arrows on screen"
            )
            rescue(rescued, arr)
            break
        last_hp = hp if hp is not None else last_hp
    end = m.t_game_job({"job": job}).get("end") or {}
    try:
        rec.wait(timeout=40)
    except subprocess.TimeoutExpired:
        rec.kill()
    say(result={"stopped": str(end.get("stopped"))[:90], "new_squares": end.get("new_squares_this_run"), "recoveries": end.get("recoveries"),
                "guard_rescue": rescued, "lowest_health": round(lowest, 3), "fights": end.get("fights"), "deaths": 0 if lowest > 0.02 else "check"})  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
