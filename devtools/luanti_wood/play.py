"""Play the wood task and count the logs (dev only). See docs/luanti-wood-task.md.

    python devtools/luanti_wood/play.py starts --seeds 7001-7060 --need 20 --out .dev-data/luanti-wood/final-starts.json
    python devtools/luanti_wood/play.py run --player ai --weights EYES.pt --starts STARTS.json --out OUT [--keep-pictures]

``starts`` uses only the game's map (no player). ``run`` drops the player at each start and gives it 120 seconds.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from game import Game
from record import (
    COLS,
    RANGE,
    ROWS,
    SUB,
    WOODS,
    not_loaded,
    seeds_of,
    still,
)

SECONDS, TOD, HZ = 120.0, 0.40, 10.0


def find_start(g, seed, r=48):
    """The first valid start going outward from the middle of the world, from the game's map only."""
    rnd = random.Random(seed)
    rings = [(0, 0)] + [(int(q * math.cos(b)), int(q * math.sin(b))) for q in (90, 180, 270, 360, 450, 540)
                        for b in (np.arange(8) * math.pi / 4 + q)]  # fmt: skip
    # only look closely where a forest can be near (the biome map needs no generated land)
    near = [
        [cx + dx, cz + dz]
        for cx, cz in rings
        for dx in (-40, 0, 40)
        for dz in (-40, 0, 40)
    ]
    names = [b[0] for b in g.cmd("biomes", at=near)["biomes"]]
    rings = [
        c
        for i, c in enumerate(rings)
        if any(n in WOODS for n in names[9 * i : 9 * i + 9])
    ]
    for cx, cz in rings:
        s = g.cmd("surface", x=cx, z=cz, r=r, timeout=60)
        tr = np.array(s.get("trunks") or np.zeros((0, 3)), float)
        if len(tr) < 4:
            continue
        h = np.array(s["heights"], int).reshape(2 * r + 1, 2 * r + 1)  # h[z, x]
        spots = [
            (x, z) for x in range(cx - 16, cx + 17) for z in range(cz - 16, cz + 17)
        ]  # keep 30 known blocks around
        rnd.shuffle(spots)
        for x, z in spots:
            y = h[z - cz + r, x - cx + r]
            # the map is read up to height 110: higher up "the top" would lie inside the mountain
            if not 1 <= y <= 100:
                continue
            near = tr[(tr[:, 1] > y - 4) & (tr[:, 1] < y + 6)]
            d = np.hypot(near[:, 0] - x, near[:, 2] - z)
            if len(d) < 4 or not 10 <= d.min() <= 30 or (d < 32).sum() < 4:
                continue
            ring = [h[z + round(q * math.sin(b)) - cz + r, x + round(q * math.cos(b)) - cx + r]
                    for q in (3, 6) for b in np.arange(8) * math.pi / 4]  # fmt: skip
            if (
                sum(abs(v - y) <= 3 for v in ring) < 12
            ):  # open, walkable ground around it
                continue
            return {"seed": seed, "x": x, "y": int(y) + 0.51, "z": z, "yaw": round(rnd.uniform(0, 2 * math.pi), 4),
                    "nearest_trunk": round(float(d.min()), 1), "logs_within_32": int((d < 32).sum())}  # fmt: skip
    return None


def cmd_starts(a):
    out, starts = Path(a.out), []
    out.parent.mkdir(parents=True, exist_ok=True)
    work = out.parent / f"work-starts-{a.port}"
    for seed in seeds_of(a.seeds):
        t = time.time()
        try:
            with Game(work, seed, display=a.display, port=a.port) as g:
                s = find_start(g, seed)
        except (RuntimeError, TimeoutError) as e:
            print(json.dumps({"seed": seed, "error": str(e)[:150]}), flush=True)
            s = None
        shutil.rmtree(work, ignore_errors=True)
        print(
            json.dumps(
                {
                    "seed": seed,
                    "valid": s is not None,
                    "seconds": round(time.time() - t, 1),
                    **(s or {}),
                }
            ),
            flush=True,
        )
        if s:
            starts.append(s)
        out.write_text(json.dumps(starts, indent=1))
        if a.need and len(starts) >= a.need:
            break
    return 0


def freeze_and_label(g, pl):
    """Stand still for a moment (punching goes on) and take the picture with its true labels (never in a test)."""
    pl.keys.hold(*(pl.keys.held & {"punch"}))
    with pl.hand.lock:
        want, pl.hand.want = pl.hand.want, (pl.hand.yaw, pl.hand.pitch)
    time.sleep(0.2)
    im = g.shot().copy()
    lab = g.cmd("label", cols=COLS, rows=ROWS, sub=SUB, range=RANGE)
    move = np.abs(g.shot()[::6, ::6].astype(np.int16) - im[::6, ::6]).max(2) > 14
    h, w = move.shape
    move[h // 2 :, w // 2 :] = False  # the swinging hand
    with pl.hand.lock:
        pl.hand.want = want
    ok = move.mean() < 0.02 and not_loaded(im, lab) < 0.03
    return (im, lab) if ok else None


def game_clock(g):
    """The game's clock minus ours, from the quickest of five answers (off by at most half of its travel time)."""
    best = None
    for _ in range(5):
        a = time.perf_counter()
        t = g.cmd("ping")["t"]
        b = time.perf_counter()
        if best is None or b - a < best[0]:
            best = (b - a, t - (a + b) / 2)
    return best[1]


def run_one(a, start, eyes, out):
    seed, work = start["seed"], out / f"work-{a.port}"
    size = tuple(int(v) for v in a.size.split("x"))
    rows, pics = [], []
    with Game(
        work,
        seed,
        display=a.display,
        port=a.port,
        size=size,
        speed=a.speed,
        quality=a.quality,
        view_range=a.view,
    ) as g:
        g.cmd(
            "surface", x=start["x"], z=start["z"], r=64, timeout=90
        )  # the same land, ready, for everyone
        tod = TOD
        if a.keep_pictures and seed % 2:  # training pictures: other times of day too
            tod = round(random.Random(seed).uniform(0.24, 0.76), 3)
        g.cmd("time", tod=tod)
        g.cmd(
            "look",
            x=start["x"],
            y=start["y"],
            z=start["z"],
            yaw=start["yaw"],
            pitch=0.0,
        )
        for _ in range(30):  # wait until the land around has arrived on the screen
            time.sleep(0.4)
            im = still(g)
            if (
                im is not None
                and not_loaded(
                    im, g.cmd("label", cols=COLS, rows=ROWS, sub=1, range=50)
                )
                < 0.02
            ):
                break
        time.sleep(1.0)
        g.focus()
        if g.shot().mean() < 10:
            raise RuntimeError("the start is dark")
        here = g.cmd("state")
        if math.dist((here["x"], here["z"]), (start["x"], start["z"])) > 0.7:
            raise RuntimeError(
                f"not at the start: {here['x']:.1f}, {here['z']:.1f} instead of {start['x']}, {start['z']}"
            )
        from player import Baseline, WoodPlayer

        pl = (
            WoodPlayer(g, eyes, speed=a.speed, seed=seed)
            if a.player == "ai"
            else Baseline(g, a.player, speed=a.speed, seed=seed)
        )
        g.cmd("logstate", on=True)
        film = None
        if a.film:
            from film import Film

            film = Film(g, out / f"{a.player}-{seed}.mp4", fps=a.fps, speed=a.speed)
        offset = game_clock(g)
        if film:
            time.sleep(0.5)
        pl.start()
        t0 = time.perf_counter()
        n, next_pic, busy = 0, 0.0, []
        while True:
            t = (time.perf_counter() - t0) * a.speed
            if t >= a.seconds:
                break
            im = g.shot()
            b = time.perf_counter()
            r = pl.step(im, t)
            busy.append(time.perf_counter() - b)
            rows.append({"t": round(t, 3), "clock": round(t0 + t / a.speed, 4), **r})
            n += 1
            if a.keep_pictures and t >= next_pic:  # training worlds only
                next_pic, z = t + a.keep_every, time.perf_counter()
                got = freeze_and_label(g, pl)
                if got:
                    pics.append(got)
                t0 += (
                    time.perf_counter() - z
                )  # the player's clock stands still meanwhile
            time.sleep(max(0.0, t0 + (n / HZ) / a.speed - time.perf_counter()))
        pl.stop()
        if film:
            film.close()
        end = g.cmd("state")
        g.cmd("logstate", on=False)
        st = [
            json.loads(x)
            for x in (g.world / "state.jsonl").read_text().splitlines()
            if x.strip()
        ]
        base = t0 + offset  # the game's clock when the player started
        gain = []
        for q in st:
            if "logs" in q and q["logs"] > (gain[-1][1] if gain else 0):
                gain.append((round((q["t"] - base) * a.speed, 2), q["logs"]))
        dug = [q["node"] for q in st if q.get("event") == "dig"]
        walked = sum(math.dist((p["x"], p["z"]), (q["x"], q["z"])) for p, q in zip([s for s in st if "x" in s and "yaw" in s][:-1], [s for s in st if "x" in s and "yaw" in s][1:]))  # fmt: skip
    if pics:
        d = out / "pictures"
        (d / "img").mkdir(parents=True, exist_ok=True)
        with (d / f"w{seed}.jsonl").open("w") as f:
            for i, (im, lab) in enumerate(pics):
                name = f"w{seed}-p{i:04d}.jpg"
                cv2.imwrite(str(d / "img" / name), cv2.resize(im[..., ::-1], (384, 216), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 93])  # fmt: skip
                f.write(json.dumps({"img": name, "world": seed, "kinds": lab["kinds"], "dists": lab["dists"], "yaw": lab["yaw"], "pitch": lab["pitch"]}) + "\n")  # fmt: skip
    (out / f"{a.player}-{seed}.events.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows)
    )
    (out / f"{a.player}-{seed}.state.jsonl").write_text("".join(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in q.items()}) + "\n" for i, q in enumerate(st) if "event" in q or len(st) <= 3000 or i % 2 == 0))  # fmt: skip
    shutil.rmtree(work, ignore_errors=True)
    return {"player": a.player, "seed": seed, "logs": end["logs"], "success": end["logs"] >= 4, "first_log_s": gain[0][0] if gain else None,
            "fourth_log_s": next((t for t, k in gain if k >= 4), None), "log_times": [t for t, _ in gain],
            "blocks_dug": len(dug), "walked": round(walked, 1), "decisions": n, "decisions_per_s": round(n / a.seconds, 1),
            "ms_per_decision": round(1000 * float(np.median(busy)), 1), "nearest_trunk": start["nearest_trunk"],
            "frame_ms": round(1000 * pl.hand.frame), 
            "clock0": round(t0, 4), "game0": round(base, 4)}  # fmt: skip


def cmd_run(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    starts = json.loads(Path(a.starts).read_text())
    if a.only:
        keep = set(seeds_of(a.only))
        starts = [s for s in starts if s["seed"] in keep]
    eyes = None
    if a.player == "ai":
        import torch

        torch.set_num_threads(1)
        from eyes import load

        eyes = load(a.weights)
    res = out / f"results-{a.player}.jsonl"
    done = (
        {json.loads(x)["seed"] for x in res.read_text().splitlines()}
        if res.exists()
        else set()
    )
    for s in starts:
        if s["seed"] in done:
            continue
        try:
            r = run_one(a, s, eyes, out)
        except (RuntimeError, TimeoutError) as e:
            r = {"player": a.player, "seed": s["seed"], "error": str(e)[:200]}
        if "error" not in r:
            with res.open("a") as f:
                f.write(json.dumps(r) + "\n")
        print(json.dumps(r), flush=True)
    rs = [json.loads(x) for x in res.read_text().splitlines()] if res.exists() else []
    if rs:
        here = Path(__file__).resolve().parent
        print(json.dumps({"player": a.player, "worlds": len(rs), "success": sum(r["success"] for r in rs),
                          "at_least_one": sum(r["logs"] > 0 for r in rs), "mean_logs": round(sum(r["logs"] for r in rs) / len(rs), 2),
                          "code": {f: hashlib.sha256((here / f).read_bytes()).hexdigest()[:16] for f in ("player.py", "eyes.py", "game.py", "play.py")},
                          "weights": hashlib.sha256(Path(a.weights).read_bytes()).hexdigest()[:16] if a.weights else None}))  # fmt: skip
    return 0


def verdict(ai, punch, rnd):
    """The rule of docs/luanti-wood-task.md, written before training: 15 of 20, and 8 more than the better baseline."""
    ok = {
        k: sum(r["logs"] >= 4 for r in v)
        for k, v in (("ai", ai), ("punch", punch), ("random", rnd))
    }
    seeds = [sorted(r["seed"] for r in v) for v in (ai, punch, rnd)]
    if not (len(seeds[0]) == 20 and seeds[0] == seeds[1] == seeds[2]):
        raise ValueError(
            "the final test needs the same 20 worlds for all three players"
        )
    passed = ok["ai"] >= 15 and ok["ai"] - max(ok["punch"], ok["random"]) >= 8
    return {"verdict": "PASS" if passed else "FAIL", "worlds_with_4_logs": ok}


def cmd_verdict(a):
    out = Path(a.out)
    read = lambda p: [
        json.loads(x) for x in (out / f"results-{p}.jsonl").read_text().splitlines()
    ]
    rs = {p: read(p) for p in ("ai", "punch", "random")}
    v = verdict(rs["ai"], rs["punch"], rs["random"])
    for p, r in rs.items():
        first = sorted(q["first_log_s"] for q in r if q["first_log_s"] is not None)
        v[p] = {
            "success": sum(q["logs"] >= 4 for q in r),
            "at_least_one_log": sum(q["logs"] > 0 for q in r),
            "mean_logs": round(sum(q["logs"] for q in r) / len(r), 2),
            "median_first_log_s": first[len(first) // 2] if first else None,
        }
    (out / "verdict.json").write_text(json.dumps(v, indent=1))
    print(json.dumps(v))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("starts")
    s.add_argument("--seeds", required=True)
    s.add_argument("--need", type=int, default=0)
    s.add_argument("--out", required=True)
    r = sub.add_parser("run")
    r.add_argument("--player", choices=["ai", "punch", "random"], required=True)
    r.add_argument("--weights")
    r.add_argument("--starts", required=True)
    r.add_argument("--only", help="only these seeds")
    r.add_argument("--out", required=True)
    r.add_argument("--seconds", type=float, default=SECONDS)
    r.add_argument("--size", default="640x360")
    r.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="slow motion for filming (the clock counts game time)",
    )
    r.add_argument("--quality", default="plain", choices=["plain", "film"])
    r.add_argument("--view", type=int, default=70)
    r.add_argument("--film", action="store_true")
    r.add_argument("--fps", type=int, default=30)
    r.add_argument(
        "--keep-pictures",
        action="store_true",
        help="save its own views with labels (training / practice worlds only)",
    )
    r.add_argument("--keep-every", type=float, default=0.8)
    v = sub.add_parser("verdict")
    v.add_argument("--out", required=True, help="folder with the three results files")
    for p in (s, r):
        p.add_argument("--display", default=":120")
        p.add_argument("--port", type=int, default=30300)
    a = ap.parse_args(argv)
    return {"starts": cmd_starts, "run": cmd_run, "verdict": cmd_verdict}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
