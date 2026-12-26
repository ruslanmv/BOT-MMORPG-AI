"""Record unbroken, labelled clips from practice matches for the temporal eyes (docs/xonotic-temporal.md).

  python devtools/xonotic_fighter/temporal/clips.py --map solarium --team blue --out <folder> --pictures 1200

Every picture is kept in order, also while dead, respawning or with the score table open: the eyes must learn when NOT to
act. The labels are read before and after each picture; when the view turned much in between, the boxes are marked as not
usable. The fixed rule plays with the game's labels as its eyes. Training arenas and practice arenas only."""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import fight_env as fe  # noqa: E402
import fighter as fr  # noqa: E402
import gentle  # noqa: E402

LEARN, PRACTICE = ("stormkeep", "solarium", "afterslime"), ("catharsis", "glowplant")
LIVE, DEAD, TABLE, OTHER = range(4)
SIDE = {5: 0, 14: 1}  # the game's team numbers -> red 0, blue 1


def screen_of(me, table: bool) -> int:
    """What the picture shows. The score table counts first: it hides the view also while we live."""
    if me is None or not me.playing or me.team not in SIDE:
        return OTHER
    return TABLE if table else DEAD if me.dead else LIVE


def boxes_of(others: list) -> list:
    """[red 0 or blue 1, player, left, top, right, bottom] of every living fighter that can be seen."""
    return [[SIDE[o.team], o.who, *(round(v, 4) for v in o.box)]
            for o in others if o.box and o.seen and not o.dead and o.team in SIDE]  # fmt: skip


def usable(before, after, most: float = 2.0) -> bool:
    if before is None or after is None or before.dead != after.dead:
        return False
    return abs((after.yaw - before.yaw + 180) % 360 - 180) < most and abs(after.pitch - before.pitch) < most  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--map", required=True, choices=LEARN + PRACTICE)
    ap.add_argument("--team", choices=("red", "blue"), default="red")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pictures", type=int, default=1200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--slow", type=float, default=0.6)
    a = ap.parse_args()
    import numpy as np

    name = a.out / f"{a.map}-{a.team}-{a.seed}.npz"
    if name.exists():
        print(json.dumps({"already": name.name}))
        return 0
    gentle.begin("recording Xonotic clips")
    if why := gentle.unsafe(*gentle.power()):
        raise SystemExit(f"stopped: {why}")
    a.out.mkdir(parents=True, exist_ok=True)
    rng, player, pics, rows, boxes = random.Random(a.seed), fr.Fighter(a.seed), [], [], []  # fmt: skip
    last, turn, table, change_at = None, (0.0, 0.0), False, time.time() + 12
    settle = 0  # the first pictures after opening or closing the table may show either
    with fe.Match(a.map, a.out / "match", team=a.team, slow=a.slow, minutes=30) as m:
        before = first = m.labels()[0]
        while len(pics) < a.pictures:
            pic, stamp, number = m.picture(), m.stamp, m.n
            me, others = m.labels()
            if (
                time.time() > change_at
            ):  # now and then somebody looks at the score table
                table = not table
                m.console("+showscores" if table else "-showscores")
                change_at = time.time() + (rng.uniform(0.6, 1.2) if table else rng.uniform(12, 25))  # fmt: skip
                settle = len(pics) + 3
            screen, good = screen_of(me, table), usable(before, me)
            seen = fr.from_labels(others) if screen == LIVE else []
            change, last = fr.changed(last, pic), pic.copy()
            sure = len(pics) >= settle
            pics.append(last)
            boxes.append(boxes_of(others) if screen == LIVE else [])
            rows.append([stamp, me.time if me else 0, number, screen if sure else -1, SIDE.get(me.team, 2) if me else 2,
                         good and sure and screen == LIVE, *turn, me.health if me else 0, me.yaw if me else 0, me.pitch if me else 0])  # fmt: skip
            act = player.act(seen, time.time(), change) if screen == LIVE else fr.Act()
            m.act(**dataclasses.asdict(act))
            turn, before = (act.yaw, act.pitch), me
        end = m.labels()[0]
    np.savez_compressed(name, pictures=np.stack(pics), rows=np.array(rows, np.float64), boxes=np.array(json.dumps(boxes)), filmed_fps=fe.FAST_FPS)  # fmt: skip
    r = np.array(rows)
    print(json.dumps({"clip": name.name, "turn_factor": round(m.factor, 2), "pictures": len(pics), "usable": int(r[:, 5].sum()),
                      "screens": [int((r[:, 3] == k).sum()) for k in range(4)], "with_fighter": sum(bool(b) for b in boxes),
                      "gap_s_median_max": [round(float(v), 3) for v in (np.median(np.diff(r[:, 0])), np.diff(r[:, 0]).max())],
                      "kills": end.kills - first.kills, "team_kills": end.team_kills - first.team_kills,
                      "hurt": [round(end.hurt_enemies - first.hurt_enemies), round(end.hurt_allies - first.hurt_allies)]}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
