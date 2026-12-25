"""Where does the driver lose? One line per track: result, the built-in drivers' times and the kind of track (dev only)."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import practice as P
import torcs as T


def kind(t):
    if not t.startswith("gen-"):
        return ""
    s = (T.GEN / t / f"{t}.xml").read_text()
    f = lambda k: [float(v) for v in re.findall(rf'name="{k}"[^>]*val="([^"]+)"', s)]  # noqa: E731, fmt: skip
    z, lg = [0, *f("z end")], f("lg")
    return f"grip {f('friction')[0]:.2f} width {f('width')[-1]:.0f} hills {max(z) - min(z):.0f}m bank {max(map(abs, f('banking end'))):.0f} minR {min(f('radius')):.0f} longest {max(lg):.0f}"  # fmt: skip


if __name__ == "__main__":
    net, seeds = str(Path(sys.argv[1]).resolve()), sys.argv[2]
    a, b = map(int, seeds.split("-"))
    st = P.stock_times()
    ts = [t for t in (f"gen-{s}" for s in range(a, b + 1)) if t in P.ref_times()]
    for r in T.many([lambda b, t=t: b.ours(t, net, 3) for t in ts], 2):
        d = st[r["track"]]
        print(f"{r['track']:9} {r['why'][:8]:8} {r.get('time', 0):7.1f} dmg {r.get('damage')} off {r.get('off')} vs inferno {r.get('time', 0) / d['inferno']:.3f} beats {P.beaten(r, st)}",
              {k: v and round(v) for k, v in d.items()}, kind(r["track"]))  # fmt: skip
