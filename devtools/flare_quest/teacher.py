"""Scripted quest teacher for Flare (docs/flare-quest-v2.md, owner's design). Dev only.

Where am I: Flare's own Developer Console (dev_mode=1, F5) inspects the tile under the cursor; the camera keeps the
hero at the screen centre, so inspecting the centre prints "Entity: <hero> | X=.., Y=.." (OCR with tesseract). No game
memory. Where can I walk: A* on the map file's collision layer (route.py). The console is open only while reading;
recorded lesson pictures are taken while it is closed (and its area is masked anyway).
"""

from __future__ import annotations

import math
import re
import subprocess
import time
from pathlib import Path

from PIL import Image

import route as rt

MAPS = Path("/usr/share/games/flare/mods/empyrean_campaign/maps")
# tile direction -> keys (Flare's angled view): S=(+1,+1) D=(+1,-1) A=(-1,+1) W=(-1,-1)
DIR_KEYS = {(1, 0): ("s", "d"), (0, 1): ("s", "a"), (-1, 0): ("w", "a"), (0, -1): ("w", "d"),
            (1, 1): ("s",), (1, -1): ("d",), (-1, 1): ("a",), (-1, -1): ("w",)}  # fmt: skip
POS = re.compile(r"Entity:\s*\S+\s*\|\s*X=([\d.]+),\s*Y=([\d.]+)")


def hero_pos(fl, shot_dir: Path):
    """(x, y) of the hero from the developer console's inspect line, or None."""
    fl._x("windowfocus", fl.wid)
    fl.key("F5")
    time.sleep(0.25)
    fl._x("mousemove", str(fl.origin[0] + 320), str(fl.origin[1] + 240), "click", "3")
    time.sleep(0.25)
    p = shot_dir / "pos.png"
    fl.shot(p)
    fl.key("F5")  # close the console again
    img = Image.open(p).convert("L")
    w, h = img.size
    for top in (
        60,
        36,
        84,
    ):  # the entity line (the first line is the cursor; it moves down when lines wrap)
        crop = img.crop(
            (8 * w // 640, top * h // 480, 460 * w // 640, (top + 22) * h // 480)
        ).resize((1356, 66))
        crop.save(shot_dir / "posline.png")
        txt = subprocess.run(["tesseract", str(shot_dir / "posline.png"), "-", "--psm", "7"],
                             capture_output=True, text=True).stdout  # fmt: skip
        m = POS.search(txt)
        if m:
            return float(m.group(1)), float(m.group(2))
    return None


def direction(dx: float, dy: float):
    a = math.atan2(dy, dx)
    best = min(
        DIR_KEYS,
        key=lambda d: abs(
            math.atan2(
                math.sin(a - math.atan2(d[1], d[0])),
                math.cos(a - math.atan2(d[1], d[0])),
            )
        ),
    )
    return DIR_KEYS[best]


def spawn_map(fl) -> str:
    """The map in the save file (Flare writes it on every map change)."""
    av = fl.home / "data" / "flare" / "saves" / "empyrean" / "1" / "avatar.txt"
    for ln in av.read_text().splitlines():
        if ln.startswith("spawn="):
            return ln.split("=", 1)[1].split(",")[0]
    return ""


def walk(
    fl,
    map_file: str,
    goal,
    shot_dir: Path,
    timeout_s=120.0,
    ahead=3,
    hold=0.45,
    log=print,
    exit_leg=True,
    rec=None,
):
    """Follow the A* route to goal (tile). For an exit leg, done only when the save file shows a new map (keeps walking
    onto the exit tile); otherwise done within 1 tile of goal. Returns True on success, False on time-out / no route."""
    coll = rt.collision(str(MAPS / map_file))
    start_map = spawn_map(fl)
    t0, path, last, still, prev_pos = time.time(), None, None, 0, None
    while time.time() - t0 < timeout_s:
        if exit_leg and spawn_map(fl) != start_map:
            time.sleep(2.0)  # let the new map finish loading
            return True
        pos = hero_pos(fl, shot_dir)
        if pos is None:
            time.sleep(
                0.5
            )  # console line not read (or loading): try again, never assume success
            continue
        here = (int(pos[0]), int(pos[1]))
        still = (
            still + 1
            if prev_pos
            and math.hypot(pos[0] - prev_pos[0], pos[1] - prev_pos[1]) < 0.15
            else 0
        )
        prev_pos = pos
        near = math.hypot(goal[0] + 0.5 - pos[0], goal[1] + 0.5 - pos[1]) < 1.5
        if near and not exit_leg:
            return True
        if near:  # on/next to the exit: step onto it
            keys = direction(goal[0] + 0.5 - pos[0] + 0.01, goal[1] + 0.5 - pos[1])
        else:
            if path is None or here not in path:
                path = rt.route_clear(coll, here, goal) or rt.route(coll, here, goal)
                if not path:
                    log({"walk": "no route", "from": here, "goal": goal})
                    return False
            i = path.index(here)
            tx, ty = path[min(len(path) - 1, i + ahead)]
            keys = direction(tx + 0.5 - pos[0], ty + 0.5 - pos[1])
        if still >= 3:  # stuck on something: try a neighbouring direction for a moment
            order = list(DIR_KEYS.values())
            keys = order[
                (order.index(keys) + (1 if (still // 3) % 2 else -1)) % len(order)
            ]
        for k in keys:
            fl._x("keydown", k)
        if rec is not None:
            rec.during(
                hold, "+".join(keys)
            )  # lesson pictures while the keys are held (console closed)
        else:
            time.sleep(hold)
        for k in keys:
            fl._x("keyup", k)
        if last != here:
            log({"t": round(time.time() - t0, 1), "pos": pos, "keys": "+".join(keys)})
        last = here
    return False


def tile_to_screen(hero, tile, lift=28):
    """Screen point (640x480 window) of a tile's centre, with the hero at the screen centre (Flare: 64x32 tiles);
    `lift` aims at a standing character's body rather than its feet."""
    dx, dy = tile[0] + 0.5 - hero[0], tile[1] + 0.5 - hero[1]
    return int(320 + (dx - dy) * 32), int(240 + (dx + dy) * 16 - lift)


def click_tile(fl, hero, tile, button="1", lift=28):
    x, y = tile_to_screen(hero, tile, lift)
    fl._x("mousemove", str(fl.origin[0] + x), str(fl.origin[1] + y), "click", button)
    return x, y


def settle(fl, target, shot_dir: Path, tol=0.22, tries=14, tap=0.12, rec=None):
    """Line up on a spot (tile coordinates) with short key taps, like a player stepping into place."""
    for _ in range(tries):
        pos = hero_pos(fl, shot_dir)
        if pos is None:
            continue
        dx, dy = target[0] - pos[0], target[1] - pos[1]
        if math.hypot(dx, dy) < tol:
            return True
        keys = direction(dx, dy)
        for k in keys:
            fl._x("keydown", k)
        if rec is not None:
            rec.during(tap, "+".join(keys))
        else:
            time.sleep(tap)
        for k in keys:
            fl._x("keyup", k)
    return False
