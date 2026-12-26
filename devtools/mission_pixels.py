"""An interpretable visual control for the default MissionWorld renderer.

Only the rendered image, objective and prior images enter the policy.
The simulator's cell geometry, colors and action names are design constants.
"""

from __future__ import annotations

import numpy as np

from bot_mmorpg.plugins.mission.navigation import DIRS, path
from bot_mmorpg.plugins.mission.policies import Policy
from bot_mmorpg.plugins.mission.skills import A
from bot_mmorpg.plugins.mission.world import COLORS

PALETTE = np.array(list(COLORS.values()), dtype=np.uint8)
INDEX = {key: i for i, key in enumerate(COLORS)}


def bag_count(frames):
    """Read green segments on the final HUD. Eight herbs fit in this display."""
    if not frames:
        return 0
    bar = frames[-1][-3]
    return int(np.all(bar == COLORS["herb"], axis=-1).sum()) // 3


def read_cells(frame):
    if frame.shape != (80, 72, 3) or frame.dtype != np.uint8:
        raise ValueError("Expected the default 9 × 9 MissionWorld RGB render")
    centers = frame[4:72:8, 4::8]
    matches = (centers[:, :, None, :] == PALETTE).all(-1)
    if not matches.any(-1).all():
        raise ValueError("Unknown board palette")
    cells = matches.argmax(-1)
    positions = np.argwhere(cells == INDEX["agent"])
    if len(positions) != 1:
        raise ValueError("Expected one avatar")
    return cells, tuple(positions[0])


def positions(cells, name):
    return set(map(tuple, np.argwhere(cells == INDEX[name])))


class PixelPlanner(Policy):
    """Plan through visible space and replan after each step. No teacher state."""

    name = "pixel_planner"

    def __init__(self, remember=True):
        self.remember = remember
        if not remember:
            self.name = "probe_after_move"

    def reset(self, kind):
        super().reset(kind)
        self.herbs = set()
        self.previous = None
        self.last_bag = 0

    def act(self, frame, world=None):
        if world is not None:
            raise ValueError("A visual player cannot accept the privileged world")
        board, me = read_cells(frame)
        monsters = positions(board, "monster")
        winding = positions(board, "wind_up")
        enemies = monsters | winding
        adjacent = {(me[0] + dr, me[1] + dc) for dr, dc in DIRS} & enemies
        herbs = positions(board, "herb")
        bag = bag_count([frame])
        # Moving on top of a herb hides it. Preserve its identity until a
        # gather changes the bar, even when a monster interrupts the pickup.
        if self.remember and me in self.herbs and bag == self.last_bag:
            herbs.add(me)
        moved = self.previous is not None and me != self.previous
        self.herbs, self.previous, self.last_bag = herbs, me, bag
        if adjacent:
            if adjacent & winding and tuple(frame[74, 54]) == (230, 230, 230):
                return A["dodge"]
            if tuple(frame[74, 42]) == (0, 220, 220):
                return A["skill"]
            return A["attack"]
        if self.kind == "farm":
            if me in herbs or (not self.remember and moved):
                return A["gather"]
            goals = herbs
        elif self.kind == "travel":
            goals = positions(board, "flag")
        else:
            goals = enemies
        # A monster can temporarily obscure the flag or herb.
        blocked = positions(board, "wall") | enemies
        for candidates in (goals, enemies):
            routes = [
                path(len(board), blocked, me, goal) for goal in sorted(candidates)
            ]
            route = min((p for p in routes if p), key=len, default=None)
            if route:
                r, c = route[0]
                return DIRS[r - me[0], c - me[1]]
        return A["stay"]
