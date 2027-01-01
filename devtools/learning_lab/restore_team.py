"""Restore the party before an attended PC test. A single fresh screen must confirm all four slots.

The statue and Barbara are the PC worker's existing recovery steps. Check the
active slot after each switch and stop on an unknown screen.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path


def verified_team(screen, front_hp, minimum=1.0):
    """The active slot has no side bar. Its health comes from the same frame's large bar."""

    def enough(value):
        return type(value) in (float, int) and minimum <= value <= 1.0

    return (
        minimum in (0.98, 1.0)
        and screen.can_switch
        and screen.active in (1, 2, 3, 4)
        and enough(front_hp)
        and all(
            slot in screen.members
            and screen.members[slot].up is True
            and enough(screen.members[slot].health)
            for slot in (1, 2, 3, 4)
            if slot != screen.active
        )
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--explorer", type=Path, required=True)
    ap.add_argument("--full", type=float, default=1.0, choices=[1.0])
    ap.add_argument(
        "--front",
        type=int,
        default=3,
        choices=(1, 2, 3, 4),
        help="the slot in front afterwards",
    )
    a = ap.parse_args(argv)
    root = a.explorer.resolve()
    os.chdir(root)  # the statue helpers use paths under the explorer checkout
    sys.path[:0] = [
        str(root / "devtools" / d)
        for d in (
            "pc_control",
            "outdoor_map",
            "outdoor_map/night",
            "genshin_finder",
            "survival",
        )
    ]
    import calibrate
    import cv2
    import explore_live as e
    import host
    import places
    import statue as statues
    import teleport as tpm
    import team

    cal = calibrate.Calibration.load(".dev-data/game_sessions/calibration.json")
    icons = tpm.load_icons(".dev-data/game_sessions/map_icons")
    icon = cv2.imread(".dev-data/game_sessions/map_icons/statue.png")
    quiet = places.outside(os.path.abspath(".dev-data/venv-ocr/Scripts/python.exe"))
    out = ".dev-data/genshin_map/restore.png"

    reader = team.Reader()

    def shot():
        if not host.send("screenshot", out=out, width=1920).get("ok"):
            raise RuntimeError("restoration screenshot refused")
        image = cv2.imread(out)
        if image is None:
            raise RuntimeError("restoration screenshot unavailable")
        return image

    def switch(slot):
        current = reader.read(shot())
        if not current.can_switch or not current.active:
            return False
        if current.active == slot:
            return True
        if current.members[slot].up is not True:
            return False
        if not host.send("key", name=str(slot), why="restore: change character").get(
            "ok"
        ):
            return False
        time.sleep(1.3)
        return reader.read(shot()).active == slot

    def restored():
        if not switch(a.front):
            return None
        frame = shot()
        sc = reader.read(frame)
        if sc.active != a.front or not sc.can_switch:
            return None
        return verified_team(sc, e.health(frame, cal))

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
            move = host.send(
                "hold", keys=["s"], seconds=1.2, why="restore: step up to the statue"
            )
            if not move.get("ok"):
                return 1
            time.sleep(8)
        full = restored()
        if full is None:
            return 1
        if full:
            print(json.dumps({"restored": True}))
            return 0
        # The statue pool can be empty. Never cast with an unconfirmed character.
        if not switch(4):
            return 1
        for key, delay in (("q", 2.5), ("e", 1.0)):
            if reader.read(shot()).active != 4:
                return 1
            if not host.send("key", name=key, why="restore: Barbara heals").get("ok"):
                return 1
            time.sleep(delay)
        for slot in (1, 2, 3, 4):
            if not switch(slot):
                return 1
            time.sleep(4.0)
        full = restored()
        if full is None:
            return 1
        if full:
            print(json.dumps({"restored": True}))
            return 0
    print(json.dumps({"restored": False}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
