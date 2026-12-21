"""Our Planet Wars bot ("planner") for Kaggle's official local engine.

Plain rules (no learning, no network). Each turn:
1. Every planet keeps what it needs against enemy fleets already flying at it.
2. Spare ships go to the targets with the best growth per ship spent, counting the
   ships that must beat the defenders (and, for enemy planets, their growth during the
   trip) and our fleets already on the way.
3. Ships are sent from the nearest planets first; a target is only attacked when the
   ships we can send in time are enough.
"""

from __future__ import annotations

import math

TURNS = 200
THREAT_TURNS = 10  # enemy planets this close count as a threat


def dist(a, b) -> int:
    return math.ceil(math.hypot(a[1] - b[1], a[2] - b[2]))


def planner(obs, config=None):
    get = obs.get if hasattr(obs, "get") else (lambda k, d=None: getattr(obs, k, d))
    me = get("player", 1)
    planets = [list(p) for p in (get("planets", []) or [])]
    fleets = get("fleets", []) or []
    step = get("step", 0) or 0
    left = TURNS - step
    mine = [p for p in planets if p[3] == me]
    if not mine:
        return []
    enemy = 3 - me

    # 1) defence: ships each of our planets must keep
    spare = {}
    for p in mine:
        need = 0
        incoming = sorted((f for f in fleets if f[3] == p[0]), key=lambda f: f[5])
        # ships that must stay here now so the planet survives every arrival
        garrison = 0
        for f in incoming:
            if f[0] == me:
                garrison += f[1]
            else:
                garrison -= f[1]
            # growth until that fleet lands
            g = garrison + p[5] * f[5]
            if g < 0:
                need = max(need, -g + 1)
        # ...plus what a nearby enemy planet could still send (waves add up)
        threat = 0
        for e in planets:
            if e[3] != enemy:
                continue
            d = dist(e, p)
            if d <= THREAT_TURNS:
                threat = max(threat, e[4] - p[5] * d + 1)
        need += max(0, threat)
        spare[p[0]] = max(0, p[4] - need)

    # 2) targets
    on_way = {}
    for f in fleets:
        on_way.setdefault(f[3], {}).setdefault(f[0], 0)
        on_way[f[3]][f[0]] += f[1]
    targets = []
    for t in planets:
        if t[3] == me:
            continue
        mine_coming = on_way.get(t[0], {}).get(me, 0)
        enemy_coming = on_way.get(t[0], {}).get(enemy, 0)
        near = sorted(mine, key=lambda p: dist(p, t))
        d = dist(near[0], t)
        if d >= left:
            continue
        defenders = t[4] + enemy_coming
        if t[3] == enemy:
            defenders += t[5] * d
        need = defenders + 1 - mine_coming
        if need <= 0:
            continue
        # value: growth for the rest of the game, per ship spent and per turn waited
        worth = t[5] * (left - d) - (0 if t[3] == enemy else 0)
        if t[3] == enemy:
            worth *= 2  # taking it also stops the enemy's growth
        score = worth / (need + 2.0 * d)
        targets.append((score, t, need))
    targets.sort(key=lambda x: -x[0])

    orders = []
    for _, t, need in targets:
        sources = sorted((p for p in mine if spare[p[0]] > 0), key=lambda p: dist(p, t))
        avail = sum(spare[p[0]] for p in sources)
        if avail < need:
            continue
        remaining = need
        for p in sources:
            if remaining <= 0:
                break
            n = min(spare[p[0]], remaining)
            if n > 0:
                orders.append([p[0], t[0], int(n)])
                spare[p[0]] -= n
                remaining -= n
    return orders
