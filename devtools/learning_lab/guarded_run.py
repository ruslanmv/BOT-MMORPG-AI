"""Attended PC worker for --stand-slot 1. Only the survival engine controls a running job.

Use the engine's final record, never the HP of whoever happens to be in front,
to report team casualties. Only explicit preparation options can restore or relocate the party.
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


def _count(record, key):
    value = record.get(key)
    return value if type(value) is int and value >= 0 else None


def engine_result(end):
    """Distinguish a failed attempt from missing evidence. Complete is not a combat pass."""
    end = end if isinstance(end, dict) else {}
    engine = end["engine"] if isinstance(end.get("engine"), dict) else {}
    team = engine["team"] if isinstance(engine.get("team"), dict) else {}
    up = engine["team_up"] if isinstance(engine.get("team_up"), dict) else {}
    slots = [up.get(i, up.get(str(i))) for i in range(1, 5)]
    fell, failed = _count(team, "fell"), _count(team, "heal_failed")
    fights = {
        k: _count(engine, k) for k in ("threats", "won", "gone_unconfirmed", "retreats")
    }
    hp = engine.get("lowest_health")
    if (
        not _count(engine, "health_samples")
        or type(hp) not in (float, int)
        or not 0 <= hp <= 1
    ):
        hp = None
    healed = _count(team, "healed")
    takeover = _count(engine, "takeovers")
    state = engine.get("state")
    stop = end.get("stopped")
    needs_person = end.get("needs_person")
    accounted = all(x is True for x in slots) and hp is not None
    if (
        fell
        or failed
        or takeover
        or needs_person
        or state == "HUMAN_TAKEOVER"
        or any(x is False for x in slots)
        or hp == 0
    ):
        status = "failed"
    elif (
        stop in ("time is up", "arrived: the end of the route")
        and state == "EXPLORE"
        and "needs_person" in end
        and accounted
        and fell == failed == takeover == 0
        and healed is not None
        and None not in fights.values()
    ):
        status = "complete"
    else:
        status = "incomplete"
    return {
        "status": status,
        "stopped": stop,
        "needs_person": needs_person,
        "new_squares": end.get("new_squares_this_run"),
        "recoveries": end.get("recoveries"),
        "guard_rescue": None,
        "lowest_health": hp,
        "fights": fights,
        "healed": healed,
        "heal_failed": failed,
        # Keep a confirmed death even when the last record is partial.
        "deaths": fell
        if fell or (status != "incomplete" and accounted and hp > 0)
        else None,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--explorer", type=Path, required=True)
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--videos", type=Path, required=True)
    ap.add_argument(
        "--low",
        type=float,
        help="accepted for compatibility, ignored by the survival engine",
    )
    ap.add_argument("--stand-slot", type=int, required=True, choices=[1])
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
    if a.low is not None:
        print(
            "Ignoring --low. Only the survival engine sets the health thresholds.",
            file=sys.stderr,
        )
    root = a.explorer
    sys.path[:0] = [
        str(root / "devtools" / d) for d in ("pc_control", "outdoor_map")
    ] + [str(root / "devtools" / "survival"), str(HERE)]
    import calibrate
    import cv2
    import explore_live as e
    import host
    import team
    from restore_team import verified_team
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
        if not host.send("screenshot", out=str(shot), width=1920).get("ok"):
            raise RuntimeError("guard screenshot was refused")
        return cv2.imread(str(shot))

    def say(**k):
        print(json.dumps({"t": round(time.time() - t0, 1), **k}), flush=True)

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
        if not r0.get("walking") or not r0.get("ok"):
            return 1
    # A previous restoration cannot certify a later landing.
    full = pic()
    if full is None or not verified_team(team.Reader().read(full), e.health(full, cal)):
        print(
            json.dumps(
                {"stop": "cannot verify all four members at full health: no test"}
            ),
            flush=True,
        )
        return 1
    t0 = time.time()
    job = m.t_game_explore({"seconds": a.seconds, "mode": "walk", "play_mode": a.play_mode, "healer_slot": 4, "teleport": a.any_places or not a.roam,
                            "quiet_places": not (a.roam or a.any_places), "items": True, "pictures": True, "watch_foes": True, "meetings": True, "fight": True,
                            "stand_slot": a.stand_slot, "fighter_level": a.fighter_level})["job"]  # fmt: skip
    say(job=job)
    try:
        rec = subprocess.Popen([sys.executable, str(root / "devtools" / "windows_pc" / "game_record.py"), "--title", "x", "--exe", "GenshinImpact.exe",
                                "--seconds", str(a.seconds + 10), "--out", str(a.videos / f"{job}.mp4"), "--size", "1920x1080", "--fps", "30"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
    except OSError:
        # Keep observing the already running job. A recording fault cannot leave it unattended.
        rec = None
        say(warning="video unavailable, continuing to monitor the job")

    while True:
        progress = m.t_game_job({"job": job})
        if not progress["running"]:
            break
        time.sleep(2.5)
    result = engine_result(progress.get("end"))
    if result["status"] != "complete":
        say(
            alert=result["needs_person"]
            or "Check the game now. Do not start another run."
        )

    recorded = False
    if rec is not None:
        try:
            recorded = rec.wait(timeout=40) == 0
        except subprocess.TimeoutExpired:
            rec.kill()
            rec.wait()
    if not recorded:
        result["recording"] = "failed"
        if result["status"] == "complete":
            result["status"] = "incomplete"
    say(result=result)
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
