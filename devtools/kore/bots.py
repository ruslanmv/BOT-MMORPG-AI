"""Our Kore Fleets bot ("planner"), written for Kaggle's official local engine.

Plain rules on top of the engine's own helpers (no learning, no network):
mine on the round trip that collects the most kore per turn, keep ships home when a
bigger enemy fleet is coming, build new shipyards on rich spots, attack only when
clearly stronger, and stop spending near the end (the score is the kore you keep).
"""

from __future__ import annotations

import math

from kaggle_environments.envs.kore_fleets.helpers import (
    Board,
    Direction,
    Point,
    ShipyardAction,
)

LAST_STEP = 399
EXPAND_UNTIL = 100  # stop founding shipyards this many steps before the end
EXPAND_PER_YARD = 40  # total ships per shipyard before founding another
MAX_YARDS = 8
DIRS = "NESW"
VEC = {"N": (0, 1), "E": (1, 0), "S": (0, -1), "W": (-1, 0)}


def min_ships(plan_len: int) -> int:
    """Smallest fleet that may fly a plan of this length (engine rule)."""
    n = 1
    while math.floor(2 * math.log(n)) + 1 < plan_len:
        n += 1
    return n


def walk(start: Point, plan: str, size: int, limit: int = 40):
    """Cells a fleet visits (engine flight rules), until it is back at ``start``."""
    pos, cells = start, []
    d, i, left = None, 0, 0
    for _ in range(limit):
        if left == 0 and i < len(plan) and plan[i] in VEC:
            d = plan[i]
            i += 1
            num = ""
            while i < len(plan) and plan[i].isdigit():
                num += plan[i]
                i += 1
            left = int(num) if num else 0
        elif left > 0:
            left -= 1
        pos = pos.translate(Point(*VEC[d]), size)
        cells.append(pos)
        if pos == start:
            return cells, True
    return cells, False


def candidate_plans() -> list[str]:
    plans = []
    for a in range(4):
        da, back = DIRS[a], DIRS[(a + 2) % 4]
        for n in range(0, 10):
            plans.append(f"{da}{n or ''}{back}")  # out and back
        for turn in (1, 3):
            db, dback2 = DIRS[(a + turn) % 4], DIRS[(a + turn + 2) % 4]
            for n in range(0, 9):
                for m in range(0, 9):
                    p = f"{da}{n or ''}{db}{m or ''}{back}{n or ''}{dback2}"
                    plans.append(p)
    return plans


PLANS = candidate_plans()


def enemy_paths(board: Board, horizon: int = 25) -> list[list[tuple]]:
    """For each future turn t (1..horizon): (cell, ships) of every enemy fleet."""
    size, me = board.configuration.size, board.current_player_id
    out = [[] for _ in range(horizon + 1)]
    for f in board.fleets.values():
        if f.player_id == me:
            continue
        plan = f.direction.to_char() + (f.flight_plan or "")
        cells, _ = walk(f.position, plan, size, limit=horizon)
        for t, c in enumerate(cells, start=1):
            out[t].append((c, f.ship_count))
    return out


def unsafe(cells, ships: int, paths, size: int) -> bool:
    """Would this route meet (or pass next to) an enemy fleet at least as big?"""
    for t, c in enumerate(cells, start=1):
        if t >= len(paths):
            break
        for e, n in paths[t]:
            if n >= ships * 0.8 and c.distance_to(e, size) <= 1:
                return True
    return False


def plan_value(
    board: Board, start: Point, plan: str, ships: int, steps_left: int, paths=None
):
    size = board.configuration.size
    cells, back = walk(start, plan, size)
    if not back or len(cells) > steps_left - 1:
        return -1.0, len(cells)
    if paths is not None and unsafe(cells, ships, paths, size):
        return -1.0, len(cells)
    rate = min(math.log(max(ships, 1)) / 20, 0.99)
    seen, kore = set(), 0.0
    for c in cells:
        if c in seen:
            continue
        seen.add(c)
        cell = board.cells.get(c)
        if cell.fleet is not None or (
            cell.shipyard and cell.shipyard.player_id != board.current_player_id
        ):
            return -1.0, len(cells)  # do not fly into others
        kore += (cell.kore or 0) * rate
    return kore / len(cells), len(cells)


def threats(board: Board, yard) -> int:
    """Ships of enemy fleets whose flight path reaches this shipyard soon."""
    size, me = board.configuration.size, board.current_player_id
    total = 0
    for f in board.fleets.values():
        if f.player_id == me:
            continue
        if f.position.distance_to(yard.position, size) > 12:
            continue
        plan = f.direction.to_char() + (f.flight_plan or "")
        cells, _ = walk(f.position, plan, size, limit=12)
        if yard.position in cells:
            total += f.ship_count
    return total


def path_to(a: Point, b: Point, size: int) -> str:
    dx = (b.x - a.x) % size
    dy = (b.y - a.y) % size
    sx, nx = ("E", dx) if dx <= size // 2 else ("W", size - dx)
    sy, ny = ("N", dy) if dy <= size // 2 else ("S", size - dy)
    p = ""
    if nx:
        p += sx + (str(nx - 1) if nx > 1 else "")
    if ny:
        p += sy + (str(ny - 1) if ny > 1 else "")
    return p


def best_new_yard(board: Board, yard) -> Point | None:
    size, me = board.configuration.size, board.current_player
    best, best_v = None, 0.0
    for dx in range(-7, 8):
        for dy in range(-7, 8):
            d = abs(dx) + abs(dy)
            if d < 4 or d > 7:
                continue
            p = yard.position.translate(Point(dx, dy), size)
            cell = board.cells.get(p)
            if cell.shipyard or cell.fleet:
                continue
            if any(p.distance_to(s.position, size) < 4 for s in me.shipyards):
                continue
            enemy = min(
                (
                    p.distance_to(s.position, size)
                    for s in board.shipyards.values()
                    if s.player_id != me.id
                ),
                default=99,
            )
            if enemy < 6:
                continue
            v = 0.0
            for i in range(-3, 4):
                for j in range(-3, 4):
                    v += board.cells.get(p.translate(Point(i, j), size)).kore or 0
            v -= 40 * d
            if v > best_v:
                best, best_v = p, v
    return best


def planner(obs, config):
    board = Board(obs, config)
    me = board.current_player
    size = board.configuration.size
    step = board.step
    steps_left = LAST_STEP - step
    spawn_cost = board.configuration.spawn_cost
    convert = board.configuration.convert_cost
    kore = me.kore
    my_ships = sum(s.ship_count for s in me.shipyards) + sum(
        f.ship_count for f in me.fleets
    )
    enemy_yards = [s for s in board.shipyards.values() if s.player_id != me.id]
    paths = enemy_paths(board)
    expanded = any("C" in (f.flight_plan or "") for f in me.fleets)

    for yard in me.shipyards:
        n = yard.ship_count
        danger = threats(board, yard)
        guard = home_guard(board, yard)
        # 1) defend: a bigger fleet is coming -> keep ships home and build more
        if danger >= n and danger > 0:
            if kore >= spawn_cost and steps_left > 5:
                k = min(yard.max_spawn, int(kore // spawn_cost))
                yard.next_action = ShipyardAction.spawn_ships(k)
                kore -= k * spawn_cost
            continue
        # 2) attack an enemy shipyard when clearly stronger
        target = min(
            enemy_yards,
            key=lambda s: yard.position.distance_to(s.position, size),
            default=None,
        )
        if target is not None and steps_left > 20:
            dist = yard.position.distance_to(target.position, size)
            need = target.ship_count + threats_against(board, target) + 25
            if dist <= 10 and n >= max(need * 1.3, 40):
                plan = path_to(yard.position, target.position, size)
                if len(plan) <= math.floor(2 * math.log(n)) + 1:
                    yard.next_action = ShipyardAction.launch_fleet_with_flight_plan(
                        n, plan
                    )
                    continue
        # 3) expand: a new shipyard on a rich spot
        saving = (
            steps_left > EXPAND_UNTIL
            and my_ships >= EXPAND_PER_YARD * len(me.shipyards)
            and len(me.shipyards) < MAX_YARDS
            and not expanded
        )
        if saving and n - guard >= convert + 8:
            spot = best_new_yard(board, yard)
            if spot is not None:
                plan = path_to(yard.position, spot, size) + "C"
                send = convert + 8
                if len(plan) <= math.floor(2 * math.log(send)) + 1:
                    yard.next_action = ShipyardAction.launch_fleet_with_flight_plan(
                        send, plan
                    )
                    expanded = True
                    continue
        # 4) mine: best round trip for the ships above the home guard
        free = n - guard
        if free < n and kore >= spawn_cost and steps_left > 40:
            k = min(yard.max_spawn, int(kore // spawn_cost))
            yard.next_action = ShipyardAction.spawn_ships(k)
            kore -= k * spawn_cost
            continue
        n = free
        if n >= 2 and steps_left > 6:
            best, best_v = None, 0.0
            for p in PLANS:
                if min_ships(len(p)) > n:
                    continue
                v, _ = plan_value(board, yard.position, p, n, steps_left, paths)
                if v > best_v:
                    best, best_v = p, v
            big_enough = n >= 21 or (
                n >= min_ships(len(best or "")) and (kore < spawn_cost or step < 30)
            )
            if best and big_enough:
                yard.next_action = ShipyardAction.launch_fleet_with_flight_plan(n, best)
                continue
        # 5) build ships while it still pays off
        if kore >= spawn_cost and steps_left > 40:
            k = min(yard.max_spawn, int(kore // spawn_cost))
            yard.next_action = ShipyardAction.spawn_ships(k)
            kore -= k * spawn_cost
    return me.next_actions


def threats_against(board: Board, yard) -> int:
    """Ships of the yard owner's fleets near it (they can come back to defend)."""
    size = board.configuration.size
    return sum(
        f.ship_count
        for f in board.fleets.values()
        if f.player_id == yard.player_id
        and f.position.distance_to(yard.position, size) <= 6
    )


def home_guard(board: Board, yard) -> int:
    """Ships to keep home: most of what a nearby enemy could send right now."""
    size = board.configuration.size
    me = board.current_player_id
    strongest = 0
    for s in board.shipyards.values():
        if s.player_id == me:
            continue
        d = yard.position.distance_to(s.position, size)
        if d > 15:
            continue
        near = sum(
            f.ship_count
            for f in board.fleets.values()
            if f.player_id == s.player_id
            and f.position.distance_to(s.position, size) <= 3
        )
        strongest = max(strongest, s.ship_count + near)
    for f in board.fleets.values():
        if f.player_id != me and f.position.distance_to(yard.position, size) <= 8:
            strongest = max(strongest, f.ship_count)
    return int(strongest * 0.8)
