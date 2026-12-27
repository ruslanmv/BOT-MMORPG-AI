"""Play the shooter task and count (dev only). See docs/luanti-shooter-task.md.

python devtools/luanti_shooter/play.py --player ai --weights EYES.pt --map littletown --seeds 101-104 --out OUT [--film] [--keep-pictures]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from game import MAPS, Game
from record import COLS, ROWS, save, seeds_of, wait_map

SECONDS, HZ = 120.0, 12.0


def run_one(a, map_name, seed, eyes, out):
    from player import RandomPlayer, Shooter

    work = out / f"work-{a.port}"
    size = tuple(int(v) for v in a.size.split("x"))
    rows, pics, minds, film = [], [], [], None
    tag = f"{a.player}-{map_name}-{seed}"
    with Game(
        work,
        seed,
        map_name=map_name,
        display=a.display,
        port=a.port,
        size=size,
        speed=a.speed,
        quality=a.quality,
    ) as g:
        wait_map(g)
        numbers = json.loads(Path(a.numbers).read_text()) if a.numbers else None
        pl = RandomPlayer(g, speed=a.speed, seed=seed) if a.player == "random" else Shooter(
            g, eyes, speed=a.speed, seed=seed, colour_blind=a.player == "colour-blind", numbers=numbers)  # fmt: skip
        g.focus()
        g.cmd("log", on=True)
        pl.start()
        pl.hand.level()
        t = time.time()
        while not g.cmd("state")["started"]:
            if time.time() - t > 40 / a.speed:
                raise RuntimeError("the round did not start")
            time.sleep(0.1)
        if a.film:
            from film import Film

            film = Film(g, out / f"{tag}.mp4", fps=a.fps, speed=a.speed)
        q = [time.perf_counter(), g.cmd("ping")["t"], time.perf_counter()]
        offset = q[1] - (q[0] + q[2]) / 2
        t0, n, next_pic, busy = time.perf_counter(), 0, 0.0, []
        due = t0
        while True:
            t = (time.perf_counter() - t0) * a.speed
            if t >= a.seconds:
                break
            im = g.shot()
            b = time.perf_counter()
            if (
                im.shape[1] != 640
            ):  # filming in high quality: the AI still gets its small picture
                im = cv2.resize(im, (640, 360), interpolation=cv2.INTER_AREA)
            r = pl.step(im, t)
            busy.append(time.perf_counter() - b)
            rows.append({"t": round(t, 3), "clock": round(b, 4), **r})
            n += 1
            if (
                a.film and hasattr(pl, "map") and n % 3 == 0
            ):  # for the overlay of the film
                minds.append(
                    (round(b, 4), pl.map.picture(pl.path)[40:121, 40:121].copy())
                )
            if (
                a.maps and hasattr(pl, "map") and n % 60 == 0
            ):  # to look at the map in its head
                mind = cv2.resize(
                    pl.map.picture(pl.path)[40:121, 40:121],
                    (360, 360),
                    interpolation=cv2.INTER_NEAREST,
                )
                cv2.imwrite(
                    str(out / f"{tag}-map-{round(t):03d}.png"),
                    np.hstack([mind, im])[..., ::-1],
                )
            steady = (
                max(map(abs, pl.hand.gap())) < 1.5
                and max(
                    map(
                        abs,
                        (pl.hand.now()[0] - r["yaw"], pl.hand.now()[1] - r["pitch"]),
                    )
                )
                < 1.0
            )
            if (
                a.keep_pictures
                and t >= next_pic
                and steady
                and r["mode"] not in ("down", "wait")
            ):  # practice games only; exact labels need a steady view
                next_pic = t + a.keep_every
                lab = g.cmd("label", cols=COLS, rows=ROWS)
                pics.append((im.copy(), lab, t))
            due = max(
                due + 1 / (HZ * a.speed), time.perf_counter() - 0.02
            )  # steady rhythm; no hurry after a slow step
            time.sleep(max(0.0, due - time.perf_counter()))
        pl.stop()
        if film:
            film.close()
        g.cmd("log", on=False)
        ev = [
            json.loads(x)
            for x in (g.world / "events.jsonl").read_text().splitlines()
            if x.strip()
        ]
    start = t0 + offset
    ev = [e for e in ev if e["t"] >= start]
    for e in ev:
        e["t"] = round((e["t"] - start) * a.speed, 3)
    hits = [
        e for e in ev if e.get("event") == "hit" and e["by"] == "player" and e["hp"] > 0
    ]
    foe, friend = (
        [h for h in hits if h["team"] != "blue"],
        [h for h in hits if h["team"] == "blue"],
    )
    steps = [e for e in ev if "yaw" in e]
    down = sum(not x["alive"] and w["alive"] for w, x in zip(steps, steps[1:]))
    if minds:
        np.savez_compressed(
            out / f"{tag}.maps.npz",
            at=np.array([m[0] for m in minds]),
            maps=np.stack([m[1] for m in minds]),
        )
    if pics:
        d = out / "pictures"
        (d / "img").mkdir(parents=True, exist_ok=True)
        keep = []
        turns = [e["t"] for e in ev if e.get("event") in ("end", "round")]
        for i, (im, lab, at) in enumerate(pics):
            if any(
                -0.8 < at - q < 1.5 for q in turns
            ):  # everybody is being put in place: picture and label may differ
                continue
            save(d, f"{tag}-{i:04d}.jpg", im, {"map": map_name, "seed": seed, "people": lab.get("people") or [], "kinds": lab["kinds"],
                 "dists": lab["dists"], "pitch": round(lab["pitch"], 4)}, keep)  # fmt: skip
        (d / f"{tag}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in keep))
    (out / f"{tag}.decisions.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows)
    )
    (out / f"{tag}.truth.jsonl").write_text(
        "".join(
            json.dumps(e) + "\n" for i, e in enumerate(ev) if "event" in e or i % 2 == 0
        )
    )
    shutil.rmtree(work, ignore_errors=True)
    return {"player": a.player, "map": map_name, "seed": seed, "enemies_down": sum(bool(h["down"]) for h in foe), "friends_down": sum(h["down"] for h in friend),
            "hits_enemy": len(foe), "hits_friend": len(friend), "shots": sum(bool(r.get("shot")) for r in rows), "times_down": down,
            "rounds_won": sum(e.get("event") == "end" and e.get("winner") == "blue" for e in ev), "rounds_lost": sum(e.get("event") == "end" and e.get("winner") == "red" for e in ev),
            "alive_share": round(float(np.mean([s["alive"] for s in steps])), 2) if steps else None, "decisions_per_s": round(n / a.seconds, 1),
            "ms_per_decision": round(1000 * float(np.median(busy)), 1), "game_steps_per_s": round(len(steps) / a.seconds, 1)}  # fmt: skip


def total(rs):
    def s(k):
        return sum(r[k] for r in rs)

    h = s("hits_enemy") + s("hits_friend")
    return {"games": len(rs), "games_with_enemy_down": sum(r["enemies_down"] > 0 for r in rs), "enemies_down": s("enemies_down"), "friends_down": s("friends_down"),
            "hits_enemy": s("hits_enemy"), "hits_friend": s("hits_friend"), "share_on_enemies": round(s("hits_enemy") / max(1, h), 3), "shots": s("shots"),
            "times_down": s("times_down"), "rounds": [s("rounds_won"), s("rounds_lost")]}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--player", choices=["ai", "colour-blind", "random"], required=True)
    ap.add_argument("--weights")
    ap.add_argument("--numbers")
    ap.add_argument("--map", required=True, choices=MAPS)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=float, default=SECONDS)
    ap.add_argument("--size", default="640x360")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--quality", default="plain", choices=["plain", "film"])
    ap.add_argument("--film", action="store_true")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--keep-pictures", action="store_true")
    ap.add_argument("--maps", action="store_true")
    ap.add_argument("--keep-every", type=float, default=0.7)
    ap.add_argument("--display", default=":120")
    ap.add_argument("--port", type=int, default=31300)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    eyes = None
    if a.player != "random":
        import torch

        torch.set_num_threads(1)
        from eyes import load

        eyes = load(a.weights)
    res = out / f"results-{a.player}.jsonl"
    done = (
        {(r["map"], r["seed"]) for r in map(json.loads, res.read_text().splitlines())}
        if res.exists()
        else set()
    )
    for seed in seeds_of(a.seeds):
        if (a.map, seed) in done:
            continue
        for _ in range(3):
            try:
                r = run_one(a, a.map, seed, eyes, out)
                break
            except (RuntimeError, TimeoutError) as e:
                r = {"map": a.map, "seed": seed, "error": str(e)[:200]}
        if "error" not in r:
            with res.open("a") as f:
                f.write(json.dumps(r) + "\n")
        print(json.dumps(r), flush=True)
    rs = [json.loads(x) for x in res.read_text().splitlines()] if res.exists() else []
    here = Path(__file__).resolve().parent
    print(
        json.dumps(
            {
                "player": a.player,
                **total(rs),
                "code": {
                    f: hashlib.sha256((here / f).read_bytes()).hexdigest()[:12]
                    for f in ("player.py", "eyes.py", "game.py", "play.py")
                },
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
