"""Our Hungry Geese bot ("survivor") for Kaggle's official local engine.

Plain rules (no learning, no network): never reverse, never step into a body, keep
away from cells another head can reach, prefer moves that keep a large open area
(flood fill) and head for the nearest food we can reach before the others.
"""

from __future__ import annotations

from collections import deque

ROWS, COLS = 7, 11
ACTIONS = {"NORTH": (-1, 0), "EAST": (0, 1), "SOUTH": (1, 0), "WEST": (0, -1)}
OPPOSITE = {"NORTH": "SOUTH", "SOUTH": "NORTH", "EAST": "WEST", "WEST": "EAST"}
SHORT, LONG = 3, 6
_last: dict[int, str] = {}


def rc(p: int):
    return divmod(p, COLS)


def move(p: int, a: str) -> int:
    r, c = rc(p)
    dr, dc = ACTIONS[a]
    return ((r + dr) % ROWS) * COLS + (c + dc) % COLS


def neighbours(p: int):
    return [move(p, a) for a in ACTIONS]


def bfs(start: int, blocked: set[int], limit: int = 77):
    """Distances from start over free cells."""
    dist = {start: 0}
    q = deque([start])
    while q and len(dist) < limit:
        p = q.popleft()
        for n in neighbours(p):
            if n not in dist and n not in blocked:
                dist[n] = dist[p] + 1
                q.append(n)
    return dist


def survivor(obs, config):
    me = obs.index
    geese = obs.geese
    mine = geese[me]
    if not mine:
        return "NORTH"
    if obs.step == 0:
        _last.pop(me, None)
    head = mine[0]
    food = set(obs.food)
    others = [g for i, g in enumerate(geese) if i != me and g]

    # Cells that will be occupied next step: every body except tails that move on
    # (a tail stays if its goose may eat this step: its head is next to food).
    blocked = set()
    for g in geese:
        if not g:
            continue
        body = g[:-1] if not any(n in food for n in neighbours(g[0])) else g
        blocked.update(body)
    danger = {n for g in others for n in neighbours(g[0])}

    # Distance of every cell to the nearest other head (who gets to food first).
    opp_dist: dict[int, int] = {}
    for g in others:
        for p, d in bfs(g[0], blocked - {g[0]}).items():
            opp_dist[p] = min(d, opp_dist.get(p, 99))

    # The score is mostly how long we survive: stay short (a long body traps itself)
    # and eat only to keep going (every 40 steps each goose loses one cell).
    hungry = len(mine) <= SHORT or ((obs.step % 40) > 30 and len(mine) <= SHORT + 2)
    full = len(mine) >= LONG
    best, best_score = None, -1e9
    for a in ACTIONS:
        if _last.get(me) == OPPOSITE[a]:
            continue
        n = move(head, a)
        if n in blocked:
            continue
        reach = bfs(n, blocked | {head})
        area = len(reach)
        score = min(area, 3 * len(mine) + 10) * 10.0
        if area < len(mine):
            score -= 400  # a trap: smaller than our own body
        if n in danger:
            score -= 300  # another head may move here too
        targets = [f for f in food if f in reach and reach[f] < opp_dist.get(f, 99)]
        if not targets:
            targets = [f for f in food if f in reach]
        if targets and not full:
            d = min(reach[f] for f in targets)
            score -= d * (6.0 if hungry else 1.0)
        if n in food:
            score += -25 if full else 15
        if score > best_score:
            best, best_score = a, score
    if best is None:  # every move is fatal: at least don't reverse
        best = next(a for a in ACTIONS if _last.get(me) != OPPOSITE[a])
    _last[me] = best
    return best
