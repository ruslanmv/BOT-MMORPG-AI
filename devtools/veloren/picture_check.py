"""First live check of the practice window, about a minute: does a picture come, does W walk, does the mouse turn?

python devtools/veloren/picture_check.py --seed 1101 --out <folder>     (starts and stops our own offline world)
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import gentle  # noqa: E402
import picture_env as pe  # noqa: E402
import quest_env as q  # noqa: E402


def for_seconds(w: pe.Window, s: float) -> list:
    out, end = [], time.time() + s
    while time.time() < end and (f := w.next(3)) is not None:
        out.append(f)
    return out


def main(argv=None) -> int:
    from PIL import Image

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1101)
    ap.add_argument("--port", type=int, default=14240)
    ap.add_argument("--root", default="H:/botmmo/vel-worlds")
    ap.add_argument("--home", default="H:/botmmo/pilot-user")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    gentle.check_size(worlds=1, players=1)
    gentle.begin("the picture check")
    r: dict = {}
    server = q.Server(a.seed, a.port, Path(a.root) / f"w{a.seed}")
    try:
        t0 = time.time()
        with pe.Window(a.port, "looker", Path(a.home), out / "client.log") as w:
            f = pe.wait_until_in_game(w, 90)
            r["in_game_s"] = round(time.time() - t0, 1) if f else None
            if f:
                still = for_seconds(w, 8)
                w.send(w=True)
                walk = for_seconds(w, 5)
                w.send(w=False)
                end = for_seconds(w, 2)[-1]
                w.send(yaw=0.5)
                right = for_seconds(w, 2)[-1]
                w.send(yaw=-0.5)
                back = for_seconds(w, 2)[-1]
                r["pictures_per_s"] = round(len(still) / 8, 1)
                r["walked_m"] = round(math.dist(walk[0].pos[:2], walk[-1].pos[:2]), 1)
                r["drift_standing_m"] = round(
                    math.dist(still[0].pos[:2], still[-1].pos[:2]), 2
                )
                r["turn_for_+0.5"] = round(pe.wrap(right.heading - end.heading), 2)
                r["turn_for_-0.5"] = round(pe.wrap(back.heading - right.heading), 2)
                r["mean_brightness"] = round(float(walk[-1].picture.mean()), 1)
                for name, x in (
                    ("still", still[-1]),
                    ("walk", walk[-1]),
                    ("right", right),
                    ("back", back),
                ):
                    Image.fromarray(x.picture).resize((640, 360)).save(
                        out / f"{name}.png"
                    )
            r["gpu_c"] = gentle.gpu_temp()
            r["exit"] = w.proc.poll()
    finally:
        server.close()
    print(json.dumps(r))
    return 0 if r.get("in_game_s") else 1


if __name__ == "__main__":
    raise SystemExit(main())
