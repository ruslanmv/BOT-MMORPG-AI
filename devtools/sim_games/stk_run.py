"""SuperTuxKart 1.5 (free, open source: GPL-3 code, CC-BY-SA art) as a test world (development only).

Uses PySuperTuxKart2 (``pystk2``). The game's own AI drives our kart; every few
steps we save the driver's view with true answers read from the game itself:

* ``scene``: does the road ahead turn left, go straight or turn right? From the
  track's centre line over the next ~25 m. Bends between "straight" and "turn"
  are left out (``null``) so the test is fair.
* ``steer`` / ``accel`` / ``brake`` / ``drift``: the game AI's own controls for
  this frame (for a model that drives).

    xvfb-run -a .dev-data/sims/venv-stk/bin/python devtools/sim_games/stk_run.py \
        frames --tracks lighthouse,zengarden --steps 1200 --seed 1 --out .dev-data/sims/runs/stk1

Needs ``pip install pystk2-gymnasium pillow`` (setup.sh stk) and a screen (Xvfb);
the game data is downloaded by pystk2 on first run, never bundled here.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

# Race tracks (not arenas, soccer fields or cut-scenes).
RACE_TRACKS = [
    "abyss", "alien_signal", "black_forest", "candela_city", "cocoa_temple",
    "cornfield_crossing", "fortmagma", "gran_paradiso_island", "hacienda", "lighthouse",
    "mines", "minigolf", "olivermath", "ravenbridge_mansion", "sandtrack", "scotland",
    "snowmountain", "snowtuxpeak", "stk_enterprise", "volcano_island", "xr591", "zengarden",
]  # fmt: skip
AHEAD_M = 25.0
STRAIGHT_DEG, TURN_DEG = 12.0, 30.0


def _dir(node) -> tuple[float, float]:
    (x0, _, z0), (x1, _, z1) = node
    dx, dz = x1 - x0, z1 - z0
    n = math.hypot(dx, dz) or 1.0
    return dx / n, dz / n


def bend_deg(nodes, dists, i: int, ahead_m: float = AHEAD_M) -> float:
    """Signed turn of the centre line from node i over the next ahead_m metres
    (+ = left, - = right, seen from above with y up)."""
    n = len(nodes)
    start = dists[i][0]
    j, guard = i, 0
    while guard < n:
        j = (j + 1) % n
        guard += 1
        d = (dists[j][0] - start) % max(dists[-1][1], 1e-6)
        if d >= ahead_m:
            break
    ax, az = _dir(nodes[i])
    bx, bz = _dir(nodes[j])
    # STK's world is left-handed (x right, y up, z forward), so this cross product is
    # positive for a RIGHT turn; we return + for left (checked by eye on screenshots
    # and against the game AI's steering, which is positive when turning right).
    cross = az * bx - ax * bz
    return -math.degrees(math.atan2(cross, ax * bx + az * bz))


CLOSE_M, CLEAR_M, LANE_M, WIDE_M = 12.0, 35.0, 3.5, 6.0


def karts_around(me_loc, me_front, others) -> list[tuple[float, float]]:
    """(metres ahead, metres to the side) of every other kart, seen from ours."""
    fx, fz = me_front[0] - me_loc[0], me_front[2] - me_loc[2]
    n = math.hypot(fx, fz) or 1.0
    fx, fz = fx / n, fz / n
    out = []
    for loc in others:
        rx, rz = loc[0] - me_loc[0], loc[2] - me_loc[2]
        out.append(
            (
                round(float(rx * fx + rz * fz), 1),
                round(float(abs(rx * fz - rz * fx)), 1),
            )
        )
    return out


def kart_scene(around) -> str | None:
    """kart_close: another kart under 12 m ahead, nearly in our path; clear: none
    within 35 m ahead in a wide cone. In between: left out (looks the same)."""
    if any(0 < a < CLOSE_M and side < LANE_M for a, side in around):
        return "kart_close"
    if not any(0 < a < CLEAR_M and side < WIDE_M for a, side in around):
        return "clear"
    return None


def scene_for(deg: float) -> str | None:
    if abs(deg) < STRAIGHT_DEG:
        return "straight"
    if abs(deg) > TURN_DEG:
        return "left_turn" if deg > 0 else "right_turn"
    return None


def run_frames(args) -> dict:
    import numpy as np
    import pystk2
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    cfg = pystk2.GraphicsConfig.hd()
    cfg.screen_width, cfg.screen_height = args.width, args.height
    pystk2.init(cfg)
    tracks = [t.strip() for t in args.tracks.split(",") if t.strip()]
    t0, n, counts = time.monotonic(), 0, {}
    with open(out / "truth.jsonl", "w") as tf:
        for ep, track in enumerate(tracks, start=1):
            rc = pystk2.RaceConfig(
                track=track,
                num_kart=args.karts,
                laps=3,
                seed=args.seed * 100 + ep,
                difficulty=rnd.choice([0, 1, 2]),
            )
            rc.players[0].controller = pystk2.PlayerConfig.Controller.AI_CONTROL
            race = pystk2.Race(rc)
            race.start()
            tr = pystk2.Track()
            tr.update()
            nodes, dists = np.array(tr.path_nodes), np.array(tr.path_distance)
            st = pystk2.WorldState()
            for step in range(1, args.steps + 1):
                race.step()
                if step < 60 or step % args.every:  # skip the start countdown
                    continue
                st.update()
                k = st.karts[0]
                node = int(k.node) if 0 <= int(k.node) < len(nodes) else 0
                deg = bend_deg(nodes, dists, node)
                act = race.get_kart_action(0)
                around = karts_around(
                    k.location, k.front, [o.location for o in st.karts[1:]]
                )
                name = f"frame_{n:05d}.jpg"
                Image.fromarray(np.asarray(race.render_data[0].image)).save(
                    out / name, quality=90
                )
                row = {
                    "frame": name,
                    "step": step,
                    "episode": ep,
                    "track": track,
                    "scene": scene_for(deg),
                    "bend_deg": round(deg, 1),
                    "steer": round(float(act.steer), 3),
                    "accel": round(float(act.acceleration), 3),
                    "brake": bool(act.brake),
                    "drift": bool(act.drift),
                    "speed": round(float(np.linalg.norm(k.velocity)), 2),
                    "on_road": bool(k.is_on_road),
                    "progress_m": round(float(k.distance_down_track), 1),
                    "karts": around,
                    "karts_scene": kart_scene(around),
                }
                tf.write(json.dumps(row) + "\n")
                key = row["scene"] or "left_out"
                counts[key] = counts.get(key, 0) + 1
                n += 1
            race.stop()
            del race
    summary = {
        "simulator": "stk",
        "frames": n,
        "tracks": tracks,
        "scenes": counts,
        "seconds": round(time.monotonic() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--tracks", default="lighthouse")
    p.add_argument("--steps", type=int, default=1200, help="steps per track")
    p.add_argument("--every", type=int, default=4)
    p.add_argument("--karts", type=int, default=5)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--width", type=int, default=480)
    p.add_argument("--height", type=int, default=270)
    p.add_argument("--out", default=".dev-data/sims/runs/stk")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
