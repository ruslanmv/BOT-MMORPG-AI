"""A mission: what to do, how much of it, and the limits it must respect."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

KINDS = ("farm", "fight", "travel")
#            what counts                       from world.state()
GOAL_FIELD = {"farm": "bag", "fight": "defeated", "travel": "flags_reached"}
CEILINGS = {
    "max_attempts": 50,
    "max_steps": 5000,
    "max_seconds": 3600.0,
    "max_actions": 100000,
}


class MissionError(ValueError):
    pass


@dataclass
class Limits:
    max_attempts: int = 3  # a try ends when the hero falls or runs out of steps; then the next try starts
    max_steps: int = 300  # per try
    max_seconds: float = 120.0  # the whole mission
    max_actions: int = 1000  # the whole mission (a resource budget)


@dataclass
class MissionSpec:
    kind: str  # farm | fight | travel
    target: int  # herbs to gather, monsters to defeat, flags to reach
    limits: Limits = field(default_factory=Limits)
    seed: int = 0
    name: str = ""

    def validate(self) -> "MissionSpec":
        e: List[str] = []
        if self.kind not in KINDS:
            e.append(f"kind must be one of {KINDS}")
        if not isinstance(self.target, int) or not 1 <= self.target <= 1000:
            e.append("target must be a whole number from 1 to 1000")
        for k, top in CEILINGS.items():
            v = getattr(self.limits, k)
            if (
                not isinstance(v, (int, float))
                or isinstance(v, bool)
                or not 0 < v <= top
            ):
                e.append(f"limits.{k} must be above 0 and at most {top}")
        if e:
            raise MissionError("; ".join(e))
        return self

    @property
    def goal_field(self) -> str:
        return GOAL_FIELD[self.kind]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MissionSpec":
        lim = Limits(**d.get("limits", {}))
        return cls(kind=d["kind"], target=int(d["target"]), limits=lim, seed=int(d.get("seed", 0)),
                   name=str(d.get("name", ""))).validate()  # fmt: skip
