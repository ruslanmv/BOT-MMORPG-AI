"""Game state -> Commander inputs (docs/sc2-commander-design.md, section 3). No pixels: python-sc2's raw API.

``snapshot(bot)`` reads a running python-sc2 BotAI (only in a game); ``encode(snap)`` turns a snapshot (a plain dict,
easy to log and test) into the model's inputs: SCALARS numbers and PLANES maps of 32 x 32.
"""

from __future__ import annotations

import numpy as np

from decisions import GRID, region_of

PLANE = 32
OWN_TYPES = ("probe", "zealot", "stalker", "adept", "immortal", "colossus", "voidray", "carrier", "oracle", "phoenix",
             "tempest", "observer")  # fmt: skip
ENEMY_CLASSES = (
    "worker",
    "light_ground",
    "armored_ground",
    "air",
    "detector",
    "static_defense",
    "caster",
    "massive",
)
PLANES = ("own_units", "own_structures", "enemy_units", "enemy_structures", "pathable")
SCALARS = (
    ["time", "minerals", "vespene", "supply_used", "supply_cap", "workers", "bases", "production", "tech",
     "threat_near_base", "enemy_army_seen", "army_value", "enemy_army_value_seen"]
    + [f"own_{t}" for t in OWN_TYPES]
    + [f"enemy_{c}" for c in ENEMY_CLASSES]
)  # fmt: skip
SCALE = {"time": 1200.0, "minerals": 2000.0, "vespene": 2000.0, "supply_used": 200.0, "supply_cap": 200.0,
         "workers": 80.0, "bases": 5.0, "production": 10.0, "tech": 5.0, "army_value": 10000.0,
         "enemy_army_value_seen": 10000.0}  # fmt: skip


def encode(snap: dict) -> tuple:
    """(scalars float32[len(SCALARS)], planes float32[len(PLANES), 32, 32]) from a snapshot dict."""
    s = np.zeros(len(SCALARS), np.float32)
    for i, name in enumerate(SCALARS):
        if name.startswith("own_") and name[4:] in OWN_TYPES:
            v = snap["army_count"].get(name[4:], 0) / 50.0
        elif name.startswith("enemy_") and name[6:] in ENEMY_CLASSES:
            v = snap["enemy_seen"].get(name[6:], 0) / 50.0
        else:
            v = float(snap.get(name, 0)) / SCALE.get(name, 1.0)
        s[i] = min(v, 4.0)
    p = np.zeros((len(PLANES), PLANE, PLANE), np.float32)
    w, h = snap["map_size"]
    for k, name in enumerate(PLANES[:4]):
        for x, y in snap["points"].get(name, []):
            cx = min(PLANE - 1, max(0, int(x / w * PLANE)))
            cy = min(PLANE - 1, max(0, int(y / h * PLANE)))
            p[k, cy, cx] += 1.0
    if snap.get("pathable") is not None:
        p[4] = np.asarray(snap["pathable"], np.float32)
    return s, np.minimum(p, 8.0) / 8.0


def snapshot(bot, enemy_memory: dict) -> dict:
    """Read the state from a python-sc2 BotAI (in a game). ``enemy_memory`` keeps the most of each enemy class
    ever seen at once (fog of war is remembered, as a player would)."""
    from sc2.ids.unit_typeid import UnitTypeId as U

    w, h = bot.game_info.map_size
    army = {t: bot.units(getattr(U, t.upper())).amount for t in OWN_TYPES}
    seen = {c: 0 for c in ENEMY_CLASSES}
    for e in bot.enemy_units:
        if e.is_snapshot:
            continue
        if e.type_id in (U.SCV, U.PROBE, U.DRONE, U.MULE):
            seen["worker"] += 1
        elif e.is_flying:
            seen["air"] += 1
        elif e.is_massive:
            seen["massive"] += 1
        elif e.is_armored:
            seen["armored_ground"] += 1
        else:
            seen["light_ground"] += 1
        if e.is_detector:
            seen["detector"] += 1
        if e.energy_max and e.energy_max > 0:
            seen["caster"] += 1
    seen["static_defense"] = bot.enemy_structures.filter(lambda s: s.can_attack).amount
    for c, n in seen.items():
        enemy_memory[c] = max(enemy_memory.get(c, 0), n)
    threats = bot.enemy_units.filter(
        lambda e: (
            bot.townhalls
            and bot.townhalls.closest_distance_to(e) < 25
            and not e.is_snapshot
        )
    )
    army_units = bot.units.filter(lambda u: u.type_id not in (U.PROBE, U.OBSERVER))
    enemy_army = bot.enemy_units.filter(lambda e: not e.is_snapshot and e.can_attack)
    known = bot.enemy_structures or None
    enemy_pt = (
        enemy_army.center
        if enemy_army
        else (known.center if known else bot.enemy_start_locations[0])
    )
    grid = bot.game_info.pathing_grid
    path = np.zeros((PLANE, PLANE), np.float32)
    for yy in range(PLANE):
        for xx in range(PLANE):
            path[yy, xx] = (
                1.0
                if grid[(int((xx + 0.5) * w / PLANE), int((yy + 0.5) * h / PLANE))]
                else 0.0
            )
    prod = bot.structures.filter(
        lambda s: s.type_id in (U.GATEWAY, U.WARPGATE, U.STARGATE, U.ROBOTICSFACILITY)
    )
    tech = bot.structures.filter(lambda s: s.type_id in (U.CYBERNETICSCORE, U.FLEETBEACON, U.ROBOTICSBAY,
                                                         U.TWILIGHTCOUNCIL, U.FORGE))  # fmt: skip
    return {
        "time": bot.time, "minerals": bot.minerals, "vespene": bot.vespene, "supply_used": bot.supply_used,
        "supply_cap": bot.supply_cap, "workers": bot.supply_workers, "bases": bot.townhalls.amount,
        "expanding": bool(bot.already_pending(U.NEXUS)), "production": prod.amount, "tech": tech.amount,
        "threat_near_base": bool(threats), "enemy_army_seen": bool(enemy_army),
        "army_value": sum(bot.calculate_unit_value(u.type_id).minerals + bot.calculate_unit_value(u.type_id).vespene
                          for u in army_units),
        "enemy_army_value_seen": sum(bot.calculate_unit_value(e.type_id).minerals
                                     + bot.calculate_unit_value(e.type_id).vespene for e in enemy_army),
        "army_count": army, "enemy_seen": dict(enemy_memory),
        "enemy_region": region_of(enemy_pt.x, enemy_pt.y, w, h),
        "enemy_start_region": region_of(bot.enemy_start_locations[0].x, bot.enemy_start_locations[0].y, w, h),
        "map_size": [w, h], "grid": GRID,
        "points": {
            "own_units": [(u.position.x, u.position.y) for u in army_units],
            "own_structures": [(s.position.x, s.position.y) for s in bot.structures],
            "enemy_units": [(e.position.x, e.position.y) for e in bot.enemy_units if not e.is_snapshot],
            "enemy_structures": [(s.position.x, s.position.y) for s in bot.enemy_structures],
        },
        "pathable": path.tolist(),
    }  # fmt: skip
