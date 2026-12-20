"""0 A.D. unit fight: a harness with simple baselines (development only, offline).

0 A.D. (Wildfire Games; code GPL-2.0, art CC-BY-SA 3.0, https://play0ad.com/) runs with its
official RL interface. Our soldiers (player 1) meet the enemy's soldiers (player 2) in the
sample "Arcadia" scenario; the enemy army is ordered to attack ours. Our side is played by a
**rule**, not a learned model yet:

* ``idle``     no orders (units still defend themselves, the game's default stance)
* ``nearest``  each soldier attacks the nearest enemy soldier
* ``focus``    everyone attacks the weakest enemy soldier (classic "focus fire")
* ``random``   a random enemy soldier, re-chosen every 10 steps

Score per fight (max ``--steps`` steps): soldiers left on each side and the share of our
soldiers' health left. Win = every enemy soldier gone while some of ours remain.
This batch only measures baselines and checks the harness; a learned or OllaBridge-planned
player is compared against these later, with its rule written first.

Must run as a normal user (0 A.D. refuses root) on a display, with the A26 ``zero_ad`` client:
    runuser -u gameplay -- env XDG_RUNTIME_DIR=/tmp xvfb-run -a -s "-screen 0 1280x720x24" \\
        python3 zad_fight.py --client /home/gameplay/zad-src --seeds 1-5 --out /home/gameplay/fight
"""

from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
import sys
import time
from pathlib import Path

SOLDIER = ("infantry", "cavalry", "champion")
STEP_S = 0.2  # one RL step = one 200 ms simulation turn (measured)
MARCH_STEPS = 150  # 30 s: both armies walk toward the middle (they start ~700 m apart)
ORDER_EVERY = (
    10  # our rule gives orders every 2 s (re-ordering every turn restarts paths)
)


FOCUS_NEAR_M = 40.0
SIGHT_M = 60.0
RETREAT_HP = 0.3  # focus_retreat: soldiers below this health step back
BACK_M = 25.0  # how far behind our line they go  # focus_near: farther than this, walk toward the target first  # focus_near: only enemies this close to our army count as targets

ENEMY_EXTRA = (
    "units/gaul/infantry_spearman_b",
    "units/gaul/infantry_javelineer_b",
    "units/gaul/infantry_slinger_b",
    "units/gaul/cavalry_swordsman_b",
)
OURS_EXTRA = ("units/spart/infantry_spearman_b", "units/spart/infantry_javelineer_b")


def army_plan(seed):
    """Per-seed variety (``--variety``): extra soldiers per side and a shifted meeting point.

    Pure and deterministic, so a seed always gives the same fight setup (tested)."""
    r = random.Random(1000003 * seed + 17)
    enemy = [r.choice(ENEMY_EXTRA) for _ in range(r.randint(1, 3))]
    ours = [r.choice(OURS_EXTRA) for _ in range(r.randint(0, 2))]
    return {
        "enemy": enemy,
        "ours": ours,
        "meet_dx": r.uniform(-40, 40),
        "meet_dz": r.uniform(-40, 40),
    }


def spawn(game, template, owner, x, z):
    """Add one soldier through the RL interface's evaluate (A26 simulation scripting)."""
    code = (f'var id = Engine.AddEntity("{template}");'
            f"Engine.QueryInterface(id, IID_Ownership).SetOwner({int(owner)});"
            f"Engine.QueryInterface(id, IID_Position).JumpTo({x:.1f}, {z:.1f}); id;")  # fmt: skip
    return game.evaluate(code)


def parse_seeds(text):
    out = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


def soldiers(state, owner):
    return [u for u in state.units(owner=owner) if any(k in u.type() for k in SOLDIER)]


def midpoint(units):
    xs = [u.position()[0] for u in units]
    zs = [u.position()[1] for u in units]
    return sum(xs) / len(xs), sum(zs) / len(zs)


def dist(a, b):
    pa, pb = a.position(), b.position()
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def orders(policy, mine, theirs, step, rnd, za, memory):
    """The actions our side sends this step (pure rules; tested)."""
    if not mine or not theirs or policy == "idle":
        return []
    if policy == "nearest":
        return [
            za.actions.attack([u], min(theirs, key=lambda e: dist(u, e))) for u in mine
        ]
    if policy == "focus":
        return [za.actions.attack(mine, min(theirs, key=lambda e: e.health(True)))]
    if policy == "focus_near":
        # weakest enemy close to our army, else the nearest one; the order is only sent
        # when the target changes (re-sending it restarts the approach)
        cx, cz = midpoint(mine)

        def gap(e):
            return math.hypot(e.position()[0] - cx, e.position()[1] - cz)

        near = [e for e in theirs if gap(e) <= FOCUS_NEAR_M]
        target = (
            min(near, key=lambda e: e.health(True)) if near else min(theirs, key=gap)
        )
        if gap(target) > SIGHT_M:
            # out of sight: an attack order on an unseen enemy is dropped, so walk closer
            memory["target"] = None
            tx, tz = target.position()
            return [za.actions.walk(mine, tx, tz)]
        if memory.get("target") == target.id():
            return []
        memory["target"] = target.id()
        return [za.actions.attack(mine, target)]
    if policy == "focus_retreat":
        # focus_near, but soldiers below RETREAT_HP step back behind our line
        hurt = [u for u in mine if u.health(True) < RETREAT_HP]
        fit = [u for u in mine if u.health(True) >= RETREAT_HP] or mine
        acts = orders("focus_near", fit, theirs, step, rnd, za, memory)
        if hurt and len(hurt) < len(mine):
            cx, cz = midpoint(fit)
            ex, ez = midpoint(theirs)
            d = math.hypot(cx - ex, cz - ez) or 1.0
            bx, bz = cx + (cx - ex) / d * BACK_M, cz + (cz - ez) / d * BACK_M
            acts.append(za.actions.walk(hurt, bx, bz))
        return acts
    if policy == "random":
        if step % 10 == 0 or memory.get("target") not in {e.id() for e in theirs}:
            memory["target"] = rnd.choice(theirs).id()
        target = next(e for e in theirs if e.id() == memory["target"])
        return [za.actions.attack(mine, target)]
    raise ValueError(policy)


def stalled(theirs, last_seen, moved_m=1.0):
    """Enemy soldiers that moved at most ``moved_m`` since the last check (pure; tested)."""
    out = []
    for e in theirs:
        before = last_seen.get(e.id())
        if before is None:
            continue
        x, z = e.position()
        if math.hypot(x - before[0], z - before[1]) <= moved_m:
            out.append(e)
    return out


def fight(game, za, config, policy, seed, steps, variety=False, enemy_policy="once"):
    rnd, memory = random.Random(seed), {}
    cfg = json.loads(config)
    cfg["settings"]["Seed"] = cfg["settings"]["AISeed"] = seed
    state = game.reset(json.dumps(cfg))
    plan = (
        army_plan(seed)
        if variety
        else {"enemy": [], "ours": [], "meet_dx": 0.0, "meet_dz": 0.0}
    )
    if variety:
        for owner, extra in ((1, plan["ours"]), (2, plan["enemy"])):
            cx, cz = midpoint(soldiers(state, owner))
            for i, t in enumerate(extra):
                spawn(game, t, owner, cx + 3 * (i + 1), cz - 3 * (i + 1))
        state = game.step([])
    last_seen = {}  # setup v3: enemy id -> position 2 s ago
    hp_prev = None
    start_mine = soldiers(state, 1)
    start_theirs = len(soldiers(state, 2))
    hp0 = sum(u.health() for u in start_mine) or 1.0
    for step in range(steps):
        mine, theirs = soldiers(state, 1), soldiers(state, 2)
        if not mine or not theirs:
            break
        acts = []
        if (
            step == 0
        ):  # the same opening for every policy: both armies march to the middle
            mx, mz = midpoint(mine + theirs)
            mx, mz = mx + plan["meet_dx"], mz + plan["meet_dz"]
            acts = [
                (1, za.actions.walk(mine, mx, mz)),
                (2, za.actions.walk(theirs, mx, mz)),
            ]
        elif step == MARCH_STEPS:  # then the enemy attacks (the game's own fighting)
            acts = [(2, za.actions.attack(theirs, mine[0]))]
        elif (
            enemy_policy == "nearest" and step > MARCH_STEPS and step % ORDER_EVERY == 0
        ):
            # setup v2: the enemy keeps fighting, every soldier attacks our nearest soldier
            acts = [(2, a) for a in orders("nearest", theirs, mine, step, rnd, za, {})]
        elif (
            enemy_policy == "stalled" and step > MARCH_STEPS and step % ORDER_EVERY == 0
        ):
            # setup v3: re-order only enemy soldiers that stood still while we lost no health
            hp_now = sum(u.health() for u in mine)
            calm = hp_prev is not None and hp_now >= hp_prev - 1e-6
            stuck = stalled(theirs, last_seen) if calm else []
            acts = [(2, a) for a in orders("nearest", stuck, mine, step, rnd, za, {})]
            last_seen = {e.id(): e.position() for e in theirs}
            hp_prev = hp_now
        if (
            step >= MARCH_STEPS and step % ORDER_EVERY == 0
        ):  # our rule, every 2 s of game time
            acts += [
                (1, a) for a in orders(policy, mine, theirs, step, rnd, za, memory)
            ]
        # the client takes the actions and their player ids as two lists
        state = game.step([a for _, a in acts], player=[p for p, _ in acts])
    mine, theirs = soldiers(state, 1), soldiers(state, 2)
    return {
        "policy": policy, "seed": seed, "steps": step + 1,
        "ours_left": len(mine), "ours_start": len(start_mine), "enemies_left": len(theirs),
        "enemies_start": start_theirs, "variety": variety, "enemy_policy": enemy_policy,
        "exchange": (start_theirs - len(theirs)) - (len(start_mine) - len(mine)),
        "decided": (not mine) or (not theirs),
        "health_left": round(sum(u.health() for u in mine) / hp0, 3),
        "win": bool(mine) and not theirs,
        # setup v3: a timeout is a loss for the side with fewer soldiers (draw if equal)
        "result": "win" if len(mine) > len(theirs) else "loss" if len(mine) < len(theirs) else "draw",
    }  # fmt: skip


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument(
        "--client", required=True, help="folder with the A26 zero_ad package"
    )
    p.add_argument(
        "--config", help="scenario JSON (default: the client's samples/arcadia.json)"
    )
    p.add_argument("--seeds", default="1-5")
    p.add_argument("--policies", default="idle,nearest,focus,random")
    p.add_argument("--steps", type=int, default=600)
    p.add_argument("--port", type=int, default=6020)
    p.add_argument(
        "--variety", action="store_true", help="per-seed extra soldiers + meeting point"
    )
    p.add_argument(
        "--enemy-policy",
        default="once",
        choices=["once", "nearest", "stalled"],
        help="once: one attack order (v1); nearest: re-order every 2 s (setup v2); "
        "stalled: re-order only soldiers that stood still while we lost no health (v3)",
    )
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    sys.path.insert(0, a.client)
    import zero_ad as za

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    config = Path(a.config or Path(a.client) / "samples" / "arcadia.json").read_text()
    proc = subprocess.Popen(["/usr/games/pyrogenesis", "-mod=public", f"--rl-interface=127.0.0.1:{a.port}"],
                            stdout=open(out / "0ad.log", "w"), stderr=subprocess.STDOUT)  # fmt: skip
    game = za.ZeroAD(f"http://127.0.0.1:{a.port}")
    rows = []
    try:
        t0 = time.time()
        while True:  # wait for the RL interface
            try:
                game.reset(config)
                break
            except Exception:  # noqa: BLE001
                if time.time() - t0 > 180 or proc.poll() is not None:
                    raise SystemExit("0 A.D. RL interface did not start (see 0ad.log)")
                time.sleep(2)
        for seed in parse_seeds(a.seeds):
            for pol in [x.strip() for x in a.policies.split(",") if x.strip()]:
                r = fight(
                    game,
                    za,
                    config,
                    pol,
                    seed,
                    a.steps,
                    variety=a.variety,
                    enemy_policy=a.enemy_policy,
                )
                rows.append(r)
                print(json.dumps(r), flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()
    summary = {}
    for pol in sorted({r["policy"] for r in rows}):
        rs = [r for r in rows if r["policy"] == pol]
        summary[pol] = {"fights": len(rs), "wins": sum(r["win"] for r in rs),
                        "mean_health_left": round(sum(r["health_left"] for r in rs) / len(rs), 3)}  # fmt: skip
    (out / "summary.json").write_text(
        json.dumps({"summary": summary, "fights": rows}, indent=1)
    )
    print(json.dumps(summary, indent=1))
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
