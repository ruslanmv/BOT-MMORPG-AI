"""One look around in each practice world (four pictures), to pick a bright one with a visible path.

python devtools/veloren/picture_look.py --seeds 1102,1103 --out <folder>      about 25 s per world
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import gentle  # noqa: E402
import picture_env as pe  # noqa: E402
import quest_env as q  # noqa: E402


def main(argv=None) -> int:
    from PIL import Image

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--port", type=int, default=14240)
    ap.add_argument("--root", default="H:/botmmo/vel-worlds")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    gentle.begin("looking at practice worlds")
    for seed in [int(s) for s in a.seeds.split(",")]:
        if 1200 < seed < 1400:
            raise SystemExit("check and final worlds are not for practice")
        server = q.Server(seed, a.port, Path(a.root) / f"w{seed}")
        try:
            home = Path(f"H:/botmmo/pilot-user-{seed}")
            with pe.Window(a.port, "looker", home, out / f"client{seed}.log") as w:
                f = pe.wait_until_in_game(w, 60)
                sheet = Image.new("RGB", (640, 90))
                time.sleep(4)
                for k, look in enumerate(((0, 1), (1, 0), (0, -1), (-1, 0))):
                    w.send(look=look)
                    time.sleep(0.8)
                    if (f := w.next()) is not None:
                        sheet.paste(Image.fromarray(f.picture), (160 * k, 0))
                sheet.save(out / f"look{seed}.png")
                print(
                    seed,
                    f.pos if f else None,
                    "brightness",
                    round(float(f.picture.mean())) if f else None,
                    flush=True,
                )
        finally:
            server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
