"""Find a route for the picture-walk lesson: the teacher walks out and back in several directions (no training).

  python devtools/veloren/picture_scout.py --seed 1101 --out <folder>

For every direction: did the teacher arrive, how long did it take, and how often was a path (brown ground) in front of
the character? The route is chosen from these numbers alone, before any network exists.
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


def path_ahead(picture) -> float:
    """Share of brown or grey ground just in front of the character (third person: below the middle)."""
    p = picture[52:74, 60:100].astype(int)
    r, g = p[..., 0], p[..., 1]
    return float(((r >= g) & (p.sum(-1) > 60)).mean())


def go(w: pe.Window, goal: tuple, seconds: float, near: float = 6.0, keep: list | None = None) -> dict:  # fmt: skip
    """The teacher walks to `goal`. Returns arrival, time and the share of pictures with a path ahead."""
    w.send(sub=[*goal[:2], goal[2]])
    t0, seen, teacher, last = time.time(), [], pe.Teacher(), None
    while time.time() - t0 < seconds:
        f = w.next(5)
        if f is None or f.dead:
            break
        last = f
        seen.append(path_ahead(f.picture))
        if keep is not None:
            keep.append(f)
        if math.dist(f.pos[:2], goal[:2]) < near:
            w.send(w=False, jump=False)
            return {
                "arrived": True,
                "s": round(time.time() - t0, 1),
                "path": round(sum(seen) / len(seen), 2),
            }
        a = teacher.act(f) or pe.Act()
        w.send(w=a.w, jump=a.jump, yaw=a.yaw)
    w.send(w=False, jump=False)
    left = round(math.dist(last.pos[:2], goal[:2])) if last else None
    return {
        "arrived": False,
        "s": round(time.time() - t0, 1),
        "left_m": left,
        "dead": bool(last and last.dead),
    }


def main(argv=None) -> int:
    from PIL import Image

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1101)
    ap.add_argument("--port", type=int, default=14240)
    ap.add_argument("--root", default="H:/botmmo/vel-worlds")
    ap.add_argument("--home", default="H:/botmmo/pilot-user")
    ap.add_argument("--far", type=float, default=180)
    ap.add_argument("--ways", type=int, default=8)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    gentle.check_size(worlds=1, players=1)
    gentle.begin("route scouting")
    server = q.Server(a.seed, a.port, Path(a.root) / f"w{a.seed}")
    try:
        with (
            pe.Window(a.port, "looker", Path(a.home), out / "client.log") as w,
            open(out / "scout.jsonl", "a", encoding="utf-8") as log,
        ):
            f = pe.wait_until_in_game(w, 90)
            if f is None:
                raise SystemExit("the window did not get into the game")
            time.sleep(6)  # let the land around load
            start = w.next().pos
            for k in range(a.ways):
                angle = 2 * math.pi * k / a.ways
                goal = (
                    start[0] + a.far * math.sin(angle),
                    start[1] + a.far * math.cos(angle),
                    start[2],
                )
                frames: list = []
                r = go(w, goal, 120, keep=frames)
                end = frames[-1].pos if frames else None
                row = {
                    "way": k,
                    "start": start,
                    "goal": goal,
                    "end": end,
                    **r,
                    "way_m": round(
                        sum(
                            math.dist(x.pos[:2], y.pos[:2])
                            for x, y in zip(frames, frames[1:])
                        )
                    ),
                }
                if frames:
                    pics = [
                        frames[int(i * (len(frames) - 1) / 5)].picture for i in range(6)
                    ]
                    sheet = Image.new("RGB", (960, 90))
                    for i, p in enumerate(pics):
                        sheet.paste(Image.fromarray(p), (i * 160, 0))
                    sheet.save(out / f"way{k}.png")
                back = go(w, start, 150)
                row["back"] = back
                log.write(json.dumps(row) + "\n")
                log.flush()
                print(json.dumps({k2: row[k2] for k2 in row if k2 not in ("start", "goal", "end")}), flush=True)  # fmt: skip
                if not back["arrived"]:
                    w.send(respawn=True)
                    time.sleep(3)
                    f = w.next()
                    if f is None:
                        break
                    if math.dist(f.pos[:2], start[:2]) > 30:
                        print(
                            json.dumps(
                                {"note": "could not get back; new start from here"}
                            ),
                            flush=True,
                        )
                        start = f.pos
                gentle.rest()
    finally:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
