"""A first, careful explorer for a real game window (development only): short steps on the compass, roads and new
places first, water never, a stop at the first sign of trouble. It needs the administrator helper (pc_control/host.py),
the owner's switch for that game, a confirmed calibration, and the camera facing north (W = north, D = east, ...).

    python devtools/outdoor_map/explore_live.py --calibration <calibration.json> --steps 20 --out <folder>

Every step: a full picture (kept only as crops), where am I on the minimap (matching against the last picture), how much
health, is the picture still normal walking (skill keys visible, not swimming, no menu). The minimap recording
(live_record.py, five a second) runs beside it for the map. Positions are minimap pixels from the start. It writes
steps.jsonl and a picture of the path. Rules: single player only; if the game ignores the keys or anything is unusual, stop.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "pc_control")]
import calibrate  # noqa: E402
import detect  # noqa: E402
import register as rg  # noqa: E402

# the keys that walk a way relative to where the camera looks (0 = straight ahead, 90 = to the right)
WAYS = {
    0: "w",
    45: "w+d",
    90: "d",
    135: "s+d",
    180: "s",
    225: "s+a",
    270: "a",
    315: "w+a",
}


def colours(crop):
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    water = (h > 85) & (h < 112) & (s > 70)
    road = (
        (s < 95) & (v > 135) & ~((s < 40) & (v > 215))
    )  # light beige, not the white icons
    return road, water


def look_ahead(crop, way, near=14, far=60):
    """Shares of road and water along one compass way on the minimap (north up)."""
    road, water = colours(crop)
    a = math.radians(way)
    rs = np.arange(near, far, 2)
    xs, ys = (96 + rs * math.sin(a)).astype(int), (96 - rs * math.cos(a)).astype(int)
    pad = [(dx, dy) for dx in (-3, 0, 3) for dy in (-3, 0, 3)]
    r = np.mean([road[ys + dy, xs + dx].mean() for dx, dy in pad])
    wt = np.mean(
        [water[ys + dy, xs + dx][: len(rs) // 2].mean() for dx, dy in pad]
    )  # water close by counts most
    return float(r), float(wt)


def road_way(crop, avoid=(), near=10, far=75, wide=40):
    """The compass way (degrees) to the nearest road pixel on the minimap, not within ``wide`` degrees of a way to avoid.
    None when no road is in sight."""
    road, water = colours(crop)
    ys, xs = np.nonzero(road & ~water)
    dx, dy = xs - 96.0, ys - 96.0
    d = np.hypot(dx, dy)
    keep = (d >= near) & (d <= far)
    if not keep.any():
        return None
    ways = (np.degrees(np.arctan2(dx[keep], -dy[keep])) % 360).round()
    for i in np.argsort(d[keep]):
        w = int(ways[i])
        if all(abs((w - v + 180) % 360 - 180) > wide for v in avoid):
            return w
    return None


def health(full, cal):
    box = cal.boxes(full).get("health")
    if box is None or box.size == 0:
        return None
    hsv = cv2.cvtColor(box, cv2.COLOR_BGR2HSV)
    lime = (
        (hsv[..., 0] > 28)
        & (hsv[..., 0] < 45)
        & (hsv[..., 1] > 150)
        & (hsv[..., 2] > 180)
    )
    cols = np.flatnonzero(lime[[1, 2, -3, -2]].any(0))
    return round((cols.max() + 1) / box.shape[1], 3) if len(cols) else 0.0


def normal(full, ref) -> float:
    """How much the corner with the skill keys looks like plain walking (1 = the same)."""
    h, w = full.shape[:2]
    a = cv2.cvtColor(
        full[int(h * 0.86) : int(h * 0.99), int(w * 0.86) : int(w * 0.99)],
        cv2.COLOR_BGR2GRAY,
    )
    return float(cv2.matchTemplate(a, ref, cv2.TM_CCOEFF_NORMED).max())


def heading(crop) -> int:
    """Where the camera looks, from the bright view cone on a north-up minimap: degrees from north, clockwise.
    Measured 2026-12-27 in Genshin Impact: 400 mouse counts turn the camera about 30 degrees (0.07-0.09 per count)."""
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    vals = []
    for a in np.radians(np.arange(0, 360, 3)):
        rs = np.arange(22, 78, 2)
        vals.append(
            g[
                (96 - rs * np.cos(a)).astype(int), (96 + rs * np.sin(a)).astype(int)
            ].mean()
        )
    v = np.array(vals) - np.median(vals)
    s = np.convolve(
        np.r_[v, v[:29]], np.ones(30) / 30, "valid"
    )  # a window 90 degrees wide
    return (int(np.argmax(s)) * 3 + 45) % 360


def face_north(cal, tmp, tries=6, per_degree=13) -> int:
    """Turn the camera until it looks north (within 12 degrees), so W walks north. Returns the last heading."""
    from host import send

    for _ in range(tries):
        off = (heading(cal.crop(shot(tmp))) + 180) % 360 - 180
        if abs(off) <= 12:
            return off
        send(
            "mouse",
            dx=int(max(-1600, min(1600, -off * per_degree))),
            dy=0,
            why="face north",
        )
        time.sleep(0.6)
    return off


def shot(path):
    from host import send

    r = send("screenshot", out=str(path), width=1920)
    if not r.get("ok"):
        raise SystemExit(f"no picture: {r}")
    return cv2.imread(str(path))


def main(argv=None) -> int:
    from host import send

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--calibration", required=True)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--hold", type=float, default=1.5)
    ap.add_argument("--out", type=Path)
    ap.add_argument(
        "--state",
        type=Path,
        help="only read one picture (saved here) and print what it shows",
    )
    a = ap.parse_args(argv)
    cal = calibrate.Calibration.load(a.calibration)
    cal.confirmed = True
    if a.state:
        full = shot(a.state)
        crop = cal.crop(full)
        ways = {
            str(w): dict(
                zip(("road", "water"), (round(v, 2) for v in look_ahead(crop, w)))
            )
            for w in WAYS
        }
        print(
            json.dumps(
                {"camera_deg": heading(crop), "health": health(full, cal), "ways": ways}
            )
        )
        return 0
    if a.out is None:
        raise SystemExit("--out is needed to explore")
    a.out.mkdir(parents=True, exist_ok=True)
    rec = subprocess.Popen([sys.executable, str(HERE / "live_record.py"), "--calibration", a.calibration, "--seconds",
                            str(a.steps * (a.hold + 2.5) + 10), "--out", str(a.out / "recording")])  # fmt: skip
    time.sleep(2)
    print(
        json.dumps({"camera_off_north": face_north(cal, a.out / "now.png")}), flush=True
    )
    full = shot(a.out / "now.png")
    h, w = full.shape[:2]
    ref = cv2.cvtColor(
        full[int(h * 0.88) : int(h * 0.97), int(w * 0.88) : int(w * 0.97)],
        cv2.COLOR_BGR2GRAY,
    )
    key, pos, keypos, hp0 = (
        rg.look(cal.crop(full)),
        np.zeros(2),
        np.zeros(2),
        health(full, cal),
    )
    visited, stuck, log = [pos.copy()], {}, a.out / "steps.jsonl"
    walls = detect.Blocked()
    why_stop, last_way = "all steps done", None
    for step in range(a.steps):
        crop = cal.crop(full)
        cam = heading(
            crop
        )  # Genshin turns the camera by itself while walking sideways (2026-12-27): measure it every step
        best = None
        for way in WAYS:
            road, water = look_ahead(crop, way)
            d = (
                np.array([math.sin(math.radians(way)), -math.cos(math.radians(way))])
                * 30  # judge newness further ahead
            )
            new = min(np.hypot(*(pos + d - v)) for v in visited)
            turn = (
                abs((way - last_way + 180) % 360 - 180) if last_way is not None else 0
            )
            keep = (
                0.6 if turn == 0 else (-1.5 if turn >= 135 else 0.0)
            )  # keep going; never straight back (2026-12-27)
            score = (
                road * 2
                + 2.0 * min(new, 40) / 40
                + keep
                - water * 6
                - stuck.get(way, 0)
                - 5 * walls.blocked(pos, way)
            )
            if best is None or score > best[0]:
                best = (
                    score,
                    way,
                    WAYS[round(((way - cam) % 360) / 45) * 45 % 360],
                    road,
                    water,
                )
        score, way, keys, road, water = best
        last_way = way
        if water > 0.2:
            why_stop = "water on every way"
            break
        far_water = look_ahead(crop, way, 14, 85)[1]
        hold = (
            a.hold * 2 if road >= 0.4 and far_water == 0 else a.hold
        )  # a clear road: walk longer (2026-12-27)
        r = send("hold", keys=keys, seconds=hold, why=f"explore: walk {way} degrees")
        if not r.get("ok"):
            why_stop = f"the helper refused: {r.get('error')}"
            break
        time.sleep(0.4)
        before = full
        full = shot(a.out / "now.png")
        hp, ok = health(full, cal), normal(full, ref)
        seen = rg.look(cal.crop(full))
        p = rg.match(seen, key.xy, key.des)
        moved = went = None
        if p is not None:
            moved = float(np.hypot(*p.at))
            went = (
                round(
                    math.degrees(
                        math.atan2(
                            p.at[0] - (pos - keypos)[0], -(p.at[1] - (pos - keypos)[1])
                        )
                    )
                    % 360
                )
                if moved > 1.5
                else None
            )
            pos = keypos + p.at
            if moved > 6:
                key, keypos = seen, pos.copy()
        step_moved = float(np.hypot(*(pos - visited[-1]))) if p is not None else None
        seen_step = detect.judge_step(
            step_moved, hold, cv2.resize(before, (160, 90)), cv2.resize(full, (160, 90))
        )
        stuck[way] = stuck.get(way, 0) + 1.5 if seen_step["stuck"] else 0
        if seen_step["wall"]:
            walls.add(pos, way)
        visited.append(pos.copy())
        row = {"step": step, "way": way, "camera": cam, "keys": keys, "went": went if p is not None else None, "road": round(road, 2), "water": round(water, 2), "moved_px": moved,
               "at": [round(float(pos[0]), 1), round(float(pos[1]), 1)], "health": hp, "walking_hud": round(ok, 2), "detect": seen_step["why"], "scene_change": seen_step["scene_change"]}  # fmt: skip
        with log.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)
        if p is None:
            why_stop = "the minimap could not be matched: lost"
            break
        if ok < 0.55:
            # Most often a rock: the character started to climb (2026-12-27). Let go and leave towards the nearest road
            # on the minimap (stepping straight back led onto the next rock among many); never towards the rock again.
            # Up to three tries; stop if the picture is still not plain walking (swimming, a menu, a fight).
            tried = [way]
            for _ in range(3):
                send("key", name="x", why="explore: let go (climbing?)")
                time.sleep(1.0)
                full = shot(a.out / "now.png")
                crop = cal.crop(full)
                cam = heading(crop)
                out = road_way(crop, avoid=tried) or (tried[-1] + 180) % 360
                tried.append(out)
                keys_out = WAYS[round(((out - cam) % 360) / 45) * 45 % 360]
                send(
                    "hold",
                    keys=keys_out,
                    seconds=1.2,
                    why=f"explore: leave the rock towards the road ({out} degrees)",
                )
                time.sleep(0.4)
                full = shot(a.out / "now.png")
                if normal(full, ref) >= 0.55:
                    break
            else:
                send("key", name="x", why="explore: let go (climbing?)")
                why_stop = "could not leave the rocks in three tries (or swimming, a menu, a fight)"
                break
            stuck[way] = stuck.get(way, 0) + 3
            key, keypos = rg.look(cal.crop(full)), pos.copy()  # matched again from here
            continue
        if hp is not None and hp0 and hp < hp0 - 0.05:
            why_stop = f"health went down ({hp0} -> {hp}): an enemy?"
            break
    (a.out / "recording.stop").write_text(
        "stop"
    )  # the recorder ends now and saves what it has
    rec.wait()
    pts = np.array(visited)
    print(
        json.dumps(
            {
                "stopped": why_stop,
                "steps": len(pts) - 1,
                "farthest_px": round(float(np.hypot(*pts.T).max()), 1),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
