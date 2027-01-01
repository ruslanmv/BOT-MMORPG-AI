"""Count post-goal labels in MissionWorld's initial demonstrations, without scoring any models."""

from __future__ import annotations

import json

from bot_mmorpg.plugins.mission.policies import Teacher
from bot_mmorpg.plugins.mission.spec import GOAL_FIELD
from bot_mmorpg.plugins.mission.world import ACTIONS, MissionWorld
from devtools.mission_bench import KINDS, STEPS, TARGET, TRAIN


def count_episode(world, teacher, kind, seed):
    """The action that achieves the goal must remain a useful pre-goal label."""
    frame = world.reset(seed)
    teacher.reset(kind)
    counts = dict(total=0, after_goal=0, stay_before=0, stay_after=0)
    for _ in range(STEPS):
        past = world.state()[GOAL_FIELD[kind]] >= TARGET[kind]
        action = teacher.act(frame, world)
        counts["total"] += 1
        counts["after_goal"] += int(past)
        if ACTIONS[action] == "stay":
            counts["stay_after" if past else "stay_before"] += 1
        frame, _, done, _ = world.step(action)
        if done:
            break
    return counts


def audit():
    # Match the original cmd_record assignment exactly. No DAgger, check or final IDs.
    totals = {k: {} for k in KINDS}
    for i, seed in enumerate(TRAIN[:180]):
        kind = KINDS[i % len(KINDS)]
        row = count_episode(MissionWorld(), Teacher(), kind, seed)
        for key, n in row.items():
            totals[kind][key] = totals[kind].get(key, 0) + n
    return totals


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
