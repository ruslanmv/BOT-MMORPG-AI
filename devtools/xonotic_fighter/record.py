"""Record labelled pictures from practice matches: python devtools/xonotic_fighter/record.py --map solarium --out <folder> --pictures 600

The fixed rule plays with the game's labels as its eyes, so the pictures show what a fighter really looks at. The game runs
in slow motion, so that a label fits its picture. Only while our player is alive."""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import fight_env as fe  # noqa: E402
import fighter as fr  # noqa: E402
import gentle  # noqa: E402

SLOW = 0.4


def steady(a, b, most: float = 2.0) -> bool:
    """The view hardly turned between the two labels around a picture; else the boxes stand beside the fighters."""
    return (
        abs((b.yaw - a.yaw + 180) % 360 - 180) < most and abs(b.pitch - a.pitch) < most
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--map", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pictures", type=int, default=600)
    ap.add_argument("--team", choices=("red", "blue"), default="red")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    import numpy as np

    gentle.begin("recording Xonotic")
    if why := gentle.unsafe(*gentle.power()):
        raise SystemExit(f"stopped: {why}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pics, boxes, player, last = [], [], fr.Fighter(a.seed), None
    t0 = time.time()
    was, walked = (
        None,
        [],
    )  # (change of the picture, real speed) after a straight step: to set fighter.STILL
    with fe.Match(a.map, out / "match", team=a.team, slow=SLOW, minutes=30) as m:
        while len(pics) < a.pictures and time.time() - t0 < 60 + a.pictures * 0.4:
            pic = m.picture()
            me, others = m.labels()
            if me is None or me.dead or not me.playing:
                m.act()
                was = None
                continue
            seen = fr.from_labels(others)
            change, last = fr.changed(last, pic), pic.copy()
            if player.straight and was and 0 < me.time - was.time < 0.5:
                # from the places: the game's own speed value stays 0 here
                walked.append((change, math.dist(me.eye[:2], was.eye[:2]) / (me.time - was.time)))  # fmt: skip
            still = was is not None and steady(was, me)
            was = me
            m.act(**dataclasses.asdict(player.act(seen, time.time(), change)))
            if still and (m.n % 2 == 0 or seen):
                pics.append(pic.copy())
                boxes.append([[int(o.ally), *o.box] for o in others if o.box and o.seen and not o.dead])  # fmt: skip
        me = m.labels()[0]
    name = f"{a.map}-{a.team}-{a.seed}"
    np.savez_compressed(out / f"{name}.npz", pictures=np.stack(pics), labels=np.array(json.dumps(boxes)))  # fmt: skip
    slow_, fast = [c for c, v in walked if v < 40], [c for c, v in walked if v > 200]
    print(json.dumps({"change_at_a_wall": [round(float(x), 3) for x in np.percentile(slow_ or [0], [50, 90])],
                      "change_when_walking": [round(float(x), 3) for x in np.percentile(fast or [0], [5, 50])],
                      "steps": [len(slow_), len(fast)]}))  # fmt: skip
    print(json.dumps({"pictures": len(pics), "with_enemy": sum(any(not b[0] for b in x) for x in boxes),
                      "with_ally": sum(any(b[0] for b in x) for x in boxes), "seconds": round(time.time() - t0), "turn_factor": round(m.factor, 2),
                      "hurt_enemies": me.hurt_enemies, "hurt_allies": me.hurt_allies, "kills": me.kills, "team_kills": me.team_kills}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
