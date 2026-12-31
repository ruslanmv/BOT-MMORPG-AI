"""Candidate features from MiniGrid’s fully observable DoorKey image."""

from collections import deque

import numpy as np

# MiniGrid 2.3.1 uses x, y indexing and stores orientation in the agent state.
EMPTY, DOOR, KEY, GOAL, AGENT = 1, 4, 5, 8, 10
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
ACTIONS = ("left", "right", "forward", "pickup", "toggle")
CONTROLS = (0, 1, 2, 3, 5)
FEATURES = ACTIONS + (
    "forward_blocked",
    "pickup_key",
    "toggle_locked",
    "toggle_with_key",
    "key_progress",
    "door_progress",
    "door_progress_with_key",
    "goal_progress",
)


def neighbor(pos, heading):
    dx, dy = DIRECTIONS[heading % 4]
    return (pos[0] + dx, pos[1] + dy)


def observe(image):
    if (
        not isinstance(image, np.ndarray)
        or image.ndim != 3
        or image.shape[-1] != 3
        or image.dtype != np.uint8
    ):
        raise ValueError("expected a symbolic MiniGrid image")
    kind, state = image[:, :, 0], image[:, :, 2]
    agents = np.argwhere(kind == AGENT)
    if len(agents) != 1:
        raise ValueError("expected exactly one DoorKey agent")
    agent = agents[0]
    pos = tuple(map(int, agent))
    facing = int(state[pos])
    if facing >= 4 or any(i == 0 or i == n - 1 for i, n in zip(pos, kind.shape)):
        raise ValueError("invalid agent orientation or position")
    walk = (
        (kind == EMPTY)
        | (kind == GOAL)
        | (kind == AGENT)
        | ((kind == DOOR) & (state == 0))
    )
    targets = []
    for mask in (kind == KEY, (kind == DOOR) & (state != 0), kind == GOAL):
        coords = np.argwhere(mask)
        targets.append(tuple(map(int, coords[0])) if len(coords) else None)
    return pos, facing, walk, targets


def distances(walk, target):
    """Object-centred walking distances. A wall can disconnect the goal."""
    if target is None:
        return {}
    result = {target: 0}
    queue = deque([target])
    while queue:
        loc = queue.popleft()
        for d in range(4):
            cell = neighbor(loc, d)
            if not (0 <= cell[0] < walk.shape[0] and 0 <= cell[1] < walk.shape[1]):
                continue
            if cell not in result and walk[cell]:
                queue.append(cell)
                result[cell] = result[loc] + 1
    return result


def candidates(image):
    """Describe all actions before the decision. No previous script actions required."""
    pos, facing, walk, targets = observe(image)
    key, door, goal = targets
    ahead = neighbor(pos, facing)
    x = np.eye(len(ACTIONS), len(FEATURES))
    x[2, 5] = not walk[ahead]
    x[3, 6] = ahead == key
    x[4, 7] = ahead == door
    x[4, 8] = ahead == door and key is None
    for target, column in ((key, 9), (door, 10), (goal, 12)):
        field = distances(walk, target)
        if pos not in field:
            continue
        for row, turn in enumerate((-1, 1, 0)):
            cell = neighbor(pos, facing + turn)
            x[row, column] = field[pos] - field.get(cell, field[pos] + 1)
    if key is None:
        x[:, 11] = x[:, 10]
    return x
