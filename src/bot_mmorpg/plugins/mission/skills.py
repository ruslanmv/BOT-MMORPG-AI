"""Fighting: which button now. Tracks skill rests (cooldowns) and reacts to a monster winding up.

The same rules the teacher uses; the ``SkillManager`` can also wrap a trained model's choice: if the model asks for a
skill that is still resting, it is changed to a plain attack instead of wasting the step.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from .world import ACTIONS, DODGE_CD, SKILL_CD

A = {n: i for i, n in enumerate(ACTIONS)}


class SkillManager:
    def __init__(self):
        self.skill_rest, self.dodge_rest = 0, 0

    def tick(self, action: int) -> None:
        """Call after every action actually sent."""
        self.skill_rest, self.dodge_rest = (
            max(0, self.skill_rest - 1),
            max(0, self.dodge_rest - 1),
        )
        if action == A["skill"] and self.skill_rest == 0:
            self.skill_rest = SKILL_CD
        if action == A["dodge"] and self.dodge_rest == 0:
            self.dodge_rest = DODGE_CD

    def sync(self, skill_cd: int, dodge_cd: int) -> None:
        self.skill_rest, self.dodge_rest = skill_cd, dodge_cd

    def fight(self, adjacent: List[Tuple[Tuple[int, int], int, bool]]) -> Optional[int]:
        """adjacent = monsters next to us as (pos, hp, winding). None = nothing to fight."""
        if not adjacent:
            return None
        if any(w for _, _, w in adjacent) and self.dodge_rest == 0:
            return A["dodge"]  # it is about to hit: dodge
        if self.skill_rest == 0 and (
            len(adjacent) >= 2 or min(h for _, h, _ in adjacent) >= 2
        ):
            return A["skill"]
        return A["attack"]

    def check(self, action: int) -> int:
        """Never waste a step on a resting skill: turn it into a plain attack (or wait for dodge)."""
        if action == A["skill"] and self.skill_rest > 0:
            return A["attack"]
        if action == A["dodge"] and self.dodge_rest > 0:
            return A["stay"]
        return action
