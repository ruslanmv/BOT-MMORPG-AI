"""Our Lux AI 2021 bot ("builder") for Kaggle's official local engine.

Plain rules (no learning, no network):
- city tiles build a worker while we have fewer workers than city tiles, else research;
- a worker with a full cargo builds a city tile next to our city during the day, or
  brings fuel home when the city would not last the coming night;
- otherwise it mines the nearest resource it may use, and workers spread out (each
  picks a different target and no two step onto the same tile).
"""

from __future__ import annotations

import math
from collections import deque

from kaggle_environments.envs.lux_ai_2021.test_agents.python.lux.constants import (
    Constants,
)
from kaggle_environments.envs.lux_ai_2021.test_agents.python.lux.game import Game

RES = Constants.RESOURCE_TYPES
DIRS = Constants.DIRECTIONS
DAY, NIGHT = 30, 10
CARRY_HOME = 40  # near night, a worker with this much cargo refuels a city
FAR_BUILD = 6  # how far a worker walks to find a free building tile
_game = {}


def _night_soon(step: int) -> bool:
    return step % (DAY + NIGHT) >= DAY - 6


def _night_turns_left(step: int, last: int = 360) -> int:
    return sum(1 for t in range(step, last) if t % (DAY + NIGHT) >= DAY)


def builder(observation, configuration):
    if observation["step"] == 0:
        g = Game()
        g._initialize(observation["updates"])
        g._update(observation["updates"][2:])
        _game[observation.player] = g
    else:
        g = _game[observation.player]
        g._update(observation["updates"])
    step = observation["step"]
    me = g.players[observation.player]
    gm = g.map
    actions = []

    tiles = [t for c in me.cities.values() for t in c.citytiles]
    workers = [u for u in me.units if u.is_worker()]
    for t in tiles:
        if t.can_act():
            actions.append(
                t.build_worker() if len(workers) < len(tiles) else t.research()
            )
            if len(workers) < len(tiles):
                workers.append(None)  # count the one being built

    usable = []
    for y in range(gm.height):
        for x in range(gm.width):
            c = gm.get_cell(x, y)
            if not c.has_resource():
                continue
            if c.resource.type == RES.COAL and not me.researched_coal():
                continue
            if c.resource.type == RES.URANIUM and not me.researched_uranium():
                continue
            usable.append(c)

    taken_targets = set()
    reserved = set()

    def step_around_cities(u, pos):
        """First step of the shortest route that never enters our city (entering
        it would drop the cargo); stay if there is no such route."""
        start, goal = (u.pos.x, u.pos.y), (pos.x, pos.y)
        moves = {
            DIRS.NORTH: (0, -1),
            DIRS.SOUTH: (0, 1),
            DIRS.EAST: (1, 0),
            DIRS.WEST: (-1, 0),
        }
        first = {start: None}
        q = deque([start])
        while q:
            x, y = q.popleft()
            if (x, y) == goal:
                break
            for d, (dx, dy) in moves.items():
                nx, ny = x + dx, y + dy
                if (
                    not (0 <= nx < gm.width and 0 <= ny < gm.height)
                    or (nx, ny) in first
                ):
                    continue
                if gm.get_cell(nx, ny).citytile is not None:
                    continue
                if (x, y) == start and (nx, ny) in reserved:
                    continue
                first[(nx, ny)] = d if (x, y) == start else first[(x, y)]
                q.append((nx, ny))
        d = first.get(goal)
        if d is None:
            reserved.add(start)
            return
        dx, dy = moves[d]
        reserved.add((start[0] + dx, start[1] + dy))
        actions.append(u.move(d))

    def step_to(u, pos):
        d = u.pos.direction_to(pos)
        nxt = u.pos.translate(d, 1)
        key = (nxt.x, nxt.y)
        cell = gm.get_cell(nxt.x, nxt.y)
        own_city = cell.citytile is not None and cell.citytile.team == me.team
        if key in reserved and not own_city:
            return
        reserved.add(key)
        actions.append(u.move(d))

    def city_needs_fuel(u):
        best, best_d = None, math.inf
        for c in me.cities.values():
            # a city that runs dry at night loses every tile at once: keep fuel
            # for the next two nights, or for every night left, whichever is less
            need = c.get_light_upkeep() * min(2 * NIGHT, _night_turns_left(step))
            if c.fuel < need:
                for t in c.citytiles:
                    d = t.pos.distance_to(u.pos)
                    if d < best_d:
                        best, best_d = t, d
        return best

    def build_spot(u):
        best, best_d = None, math.inf
        for t in tiles:
            for d in (DIRS.NORTH, DIRS.SOUTH, DIRS.EAST, DIRS.WEST):
                p = t.pos.translate(d, 1)
                if not (0 <= p.x < gm.width and 0 <= p.y < gm.height):
                    continue
                c = gm.get_cell(p.x, p.y)
                if (
                    c.has_resource()
                    or c.citytile is not None
                    or (p.x, p.y) in taken_targets
                ):
                    continue
                dd = p.distance_to(u.pos)
                if dd < best_d:
                    best, best_d = p, dd
        if best is not None:
            return best
        # no free tile touches a city: the nearest free tile near the worker
        for r in range(1, FAR_BUILD + 1):
            for dx in range(-r, r + 1):
                for dy in (-(r - abs(dx)), r - abs(dx)):
                    x, y = u.pos.x + dx, u.pos.y + dy
                    if not (0 <= x < gm.width and 0 <= y < gm.height):
                        continue
                    c = gm.get_cell(x, y)
                    if (
                        c.has_resource()
                        or c.citytile is not None
                        or (x, y) in taken_targets
                    ):
                        continue
                    return c.pos
        return None

    for u in me.units:
        if not u.is_worker() or not u.can_act():
            reserved.add((u.pos.x, u.pos.y))
            continue
        full = u.get_cargo_space_left() == 0
        carrying = 100 - u.get_cargo_space_left()
        if _night_soon(step) and carrying >= CARRY_HOME and tiles:
            hungry = city_needs_fuel(u)
            if hungry is not None:
                step_to(u, hungry.pos)
                continue
        if full:
            if not tiles and u.can_build(gm):
                actions.append(u.build_city())
                continue
            hungry = city_needs_fuel(
                u
            )  # fuel first: never grow a city that can't last a night
            if hungry is not None:
                step_to(u, hungry.pos)
                continue
            if _night_soon(step) and tiles:
                t = min(tiles, key=lambda t: t.pos.distance_to(u.pos))
                step_to(u, t.pos)  # no new tiles right before night: fuel first
                continue
            if u.can_build(gm) and any(t.pos.is_adjacent(u.pos) for t in tiles):
                actions.append(u.build_city())
                continue
            spot = build_spot(u)
            if spot is not None:
                taken_targets.add((spot.x, spot.y))
                step_around_cities(u, spot)
                continue
            if tiles:
                t = min(tiles, key=lambda t: t.pos.distance_to(u.pos))
                step_to(u, t.pos)
            continue
        # mine: nearest usable resource no other worker targets
        best, best_d = None, math.inf
        for c in usable:
            k = (c.pos.x, c.pos.y)
            if k in taken_targets:
                continue
            d = c.pos.distance_to(u.pos)
            if d < best_d:
                best, best_d = c, d
        if best is not None:
            taken_targets.add((best.pos.x, best.pos.y))
            if best_d > 0:
                step_to(u, best.pos)
            else:
                reserved.add((u.pos.x, u.pos.y))
    return actions
