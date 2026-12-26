"""Who plays: the teacher (reads the world's truth), simple players, and trained models (see only the picture)."""

from __future__ import annotations

import random
from typing import Optional

import numpy as np

from .navigation import step_towards
from .skills import A, SkillManager
from .world import ACTIONS, MissionWorld


class Policy:
    name = "policy"
    sees_truth = False

    def reset(self, kind: str) -> None:
        self.kind = kind

    def act(self, frame: np.ndarray, world: Optional[MissionWorld] = None) -> int:
        raise NotImplementedError


class Teacher(Policy):
    """The scripted expert: dodges wind-ups, uses the skill when it pays off, walks the shortest way to the goal."""

    name, sees_truth = "teacher", True

    def __init__(self):
        self.skills = SkillManager()

    def act(self, frame, world=None):
        s = world.state()
        self.skills.sync(s["skill_cd"], s["dodge_cd"])
        me, size = s["agent"], s["size"]
        mons = s["monsters"]
        adj = [m for m in mons if abs(m[0][0] - me[0]) + abs(m[0][1] - me[1]) == 1]
        f = self.skills.fight(adj)
        if (
            f is not None
        ):  # a monster next to us blocks every mission: deal with it first
            return f
        blocked = set(s["walls"]) | {m[0] for m in mons}
        if self.kind == "farm":
            if me in s["herbs"]:
                return A["gather"]
            targets = s["herbs"]
        elif self.kind == "fight":
            targets = [m[0] for m in mons]
        else:
            i = s["flags_reached"]
            targets = s["flags"][i : i + 1]
        best = None
        for t in sorted(targets, key=lambda t: abs(t[0] - me[0]) + abs(t[1] - me[1])):
            d = step_towards(size, blocked - {t}, me, t)
            if d is not None:
                best = d
                break
        return best if best is not None else A["stay"]


class RandomPlayer(Policy):
    name = "random"

    def __init__(self, seed: int = 0):
        self.rnd = random.Random(seed)

    def act(self, frame, world=None):
        return self.rnd.randrange(len(ACTIONS))


class ModelPlayer(Policy):
    """A trained network that sees only the picture (see temporal.py). ``skills`` keeps it from wasting resting skills."""

    def __init__(self, net, name: str, device: str = "cpu"):
        import torch

        self.net, self.name, self.device, self.torch = (
            net.eval().to(device),
            name,
            device,
            torch,
        )
        self.skills = SkillManager()

    def reset(self, kind: str) -> None:
        super().reset(kind)
        self.net.reset_stream()
        self.skills = SkillManager()

    def propose(self, frame: np.ndarray) -> int:
        """Observe every frame, including those controlled by a teacher or recovery."""
        with self.torch.no_grad():
            logits = self.net.stream(frame, self.kind)
        return self.skills.check(int(logits.argmax()))

    def commit(self, action: int) -> None:
        """Advance cooldowns once, with the action actually sent to the world."""
        self.skills.tick(action)

    def act(self, frame, world=None):
        a = self.propose(frame)
        self.commit(a)
        return a
