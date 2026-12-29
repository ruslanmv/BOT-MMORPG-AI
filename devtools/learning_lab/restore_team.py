"""Before every live test: the whole team at full health (owner, 2026-12-29: "recover all your team before each test, so all tests
have the same health"). Teleports to a Statue of the Seven in a quiet place (free: it revives and heals the whole team), steps up
to it, waits, then checks each of the four members' health by switching to them one by one. Repeats once if someone is not full.
Exit code 0 = everyone at least --full; 1 = not (the test must not start).

    python devtools/learning_lab/restore_team.py --explorer C:/workspace/wt-outdoor [--full 0.95]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--explorer", type=Path, required=True)
    ap.add_argument("--full", type=float, default=0.94)
    ap.add_argument("--front", default="3", help="the slot in front afterwards")
    a = ap.parse_args(argv)
    root = a.explorer
    os.chdir(root)  # the statue helpers use paths under the explorer checkout
    sys.path[:0] = [
        str(root / "devtools" / d)
        for d in ("pc_control", "outdoor_map", "outdoor_map/night", "genshin_finder")
    ]
    import calibrate
    import cv2
    import explore_live as e
    import host
    import places
    import statue as statues
    import teleport as tpm

    cal = calibrate.Calibration.load(".dev-data/game_sessions/calibration.json")
    icons = tpm.load_icons(".dev-data/game_sessions/map_icons")
    icon = cv2.imread(".dev-data/game_sessions/map_icons/statue.png")
    quiet = places.outside(os.path.abspath(".dev-data/venv-ocr/Scripts/python.exe"))
    out = ".dev-data/genshin_map/restore.png"

    def shot():
        host.send("screenshot", out=out, width=1920)
        return cv2.imread(out)

    def team() -> dict:
        hp = {}
        for slot in ("1", "2", "3", "4"):
            host.send("key", name=slot, why="restore: look at this member's health")
            time.sleep(1.3)
            hp[slot] = e.health(shot(), cal)
        host.send("key", name=a.front, why="restore: back to the one in front")
        time.sleep(1.0)
        return hp

    for attempt in (1, 2):
        hud = statues.hud_now(e.Hud, shot(), None)
        walking = statues.walking_screen(icons, hud, lambda im: e.health(im, cal))
        r = statues.jump(host.send, shot, icons, icon, tpm.Areas(".dev-data/game_sessions/memory/area.json"), walking, time.sleep, quiet, view=cal.crop)  # fmt: skip
        print(
            json.dumps(
                {
                    "attempt": attempt,
                    "statue": {k: r.get(k) for k in ("ok", "code", "why", "walking")},
                }
            ),
            flush=True,
        )
        if not r.get("walking", False):
            return 1
        if r.get("ok"):
            host.send(
                "hold", keys=["s"], seconds=1.2, why="restore: step up to the statue"
            )
            time.sleep(8)
        hp = team()
        print(json.dumps({"attempt": attempt, "health": hp}), flush=True)
        if all(v is not None and v >= a.full for v in hp.values()):
            print(json.dumps({"restored": True}))
            return 0
        # plan B (2026-12-29: the statue's healing pool was used up and healed nobody): Barbara's burst heals all, her skill whoever is in front
        host.send("key", name="4", why="restore: Barbara")
        time.sleep(1.3)
        host.send("key", name="q", why="restore: Barbara burst heals everyone")
        time.sleep(2.5)
        host.send("key", name="e", why="restore: Barbara skill")
        time.sleep(1.0)
        for slot in ("1", "2", "3", "4"):
            host.send(
                "key", name=slot, why="restore: bring each one into Barbara's skill"
            )
            time.sleep(4.0)
        hp = team()
        print(json.dumps({"attempt": attempt, "after_barbara": hp}), flush=True)
        if all(v is not None and v >= a.full for v in hp.values()):
            print(json.dumps({"restored": True}))
            return 0
    print(json.dumps({"restored": False}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
