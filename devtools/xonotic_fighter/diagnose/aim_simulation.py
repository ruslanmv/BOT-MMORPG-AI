"""How often is the crosshair on a moving enemy? A small world without the game, to compare aiming rules in seconds.
It only chooses what is worth trying in practice matches; it proves nothing about real fights.

  python devtools/xonotic_fighter/diagnose/aim_simulation.py"""

import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE)]
import fighter as fr  # noqa: E402

TX, TY = 4 / 3, 0.75


def fight(rule, seed: int, age: float, work: float, missed: float = 0.25, fps: int = 10, seconds: float = 12.0) -> tuple:  # fmt: skip
    """(share of the time on him, share of the shots that would hit). Enemy: random steps, 300 units a second."""
    r, dt = random.Random(seed), 0.005
    x = y = vx = vy = yaw = pitch = 0.0  # we look along +y; yaw to the right
    ex, ey, evx, evy, turn = r.uniform(-300, 300), r.uniform(350, 900), 0.0, 0.0, 0.0
    pics, orders, act, due = [], [], fr.Act(), 0.3
    on = n = hits = shots = 0
    for k in range(int(seconds / dt)):
        t = k * dt
        if t > turn:
            a, turn = r.uniform(0, 2 * math.pi), t + r.uniform(0.5, 1.5)
            evx, evy = 300 * math.cos(a), 300 * math.sin(a)
        ex, ey = ex + evx * dt, ey + evy * dt
        while orders and orders[0][0] <= t:
            act = orders.pop(0)[1]
        ahead, aside = act.forward - act.back, act.right - act.left
        norm = 360 / max(1, math.hypot(ahead, aside))
        a = math.radians(yaw)
        wx = norm * (ahead * math.sin(a) + aside * math.cos(a))
        wy = norm * (ahead * math.cos(a) - aside * math.sin(a))
        vx, vy = vx + (wx - vx) * dt / 0.08, vy + (wy - vy) * dt / 0.08
        x, y = x + vx * dt, y + vy * dt
        yaw, pitch = yaw + act.yaw * dt, max(-89, min(89, pitch + act.pitch * dt))
        d = max(60.0, math.hypot(ex - x, ey - y))
        off = (math.degrees(math.atan2(ex - x, ey - y)) - yaw + 180) % 360 - 180
        pics.append((t, off, d, pitch))
        good = abs(off) < math.degrees(math.atan(16 / d)) and abs(pitch - 3) < math.degrees(math.atan(34 / d))  # fmt: skip
        n, on = n + 1, on + good
        if act.fire:
            shots, hits = shots + 1, hits + good
        if t >= due:
            due += 1 / fps
            _, o, dd, p = pics[max(0, len(pics) - 1 - int(age / dt))]
            seen = []
            if abs(o) < 52 and r.random() > missed:
                px = 0.5 + math.tan(math.radians(o)) / TX / 2
                py = 0.5 + math.tan(math.radians(3 - p)) / TY / 2
                size = min(1.0, 69 / dd / (2 * TY))
                if 0 < py < 1:
                    seen = [fr.Seen(False, px + r.gauss(0, 0.004), py + r.gauss(0, 0.008), size)]  # fmt: skip
            orders.append((t + work, rule.act(seen, t, 1.0)))
    return on / n, hits / max(1, shots), shots * dt


def table(make, **kw) -> list:
    got = [fight(make(s), s, **kw) for s in range(60)]
    return [round(sum(g[i] for g in got) / len(got), 3) for i in range(3)]


if __name__ == "__main__":
    for age, work in ((0.05, 0.035), (0.03, 0.03), (0.08, 0.06)):
        print(
            f"picture {age} s old, answer after {work} s: on him, hits, seconds of fire"
        )
        print("   first rule", table(fr.Fighter, age=age, work=work))
        for pull in (4, 6, 8, 10):

            def make(s, pull=pull):
                r = fr.Sharp(s)
                r.PULL = float(pull)
                return r

            print("   sharp, pull", pull, table(make, age=age, work=work), "20 a second", table(make, age=age, work=work, fps=20))  # fmt: skip
