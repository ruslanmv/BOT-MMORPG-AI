"""The Commander's decision set (docs/sc2-commander-design.md, section 3) and the scripted teacher.

One decision every DECIDE_EVERY game-seconds, four parts:
  macro  : what to spend on next          (MACRO)
  army   : which army to build            (ARMY)
  stance : what the army does             (STANCE)
  target : where (one of 16 map regions, a 4 x 4 grid; used by harass / attack)

The teacher is Skyfleet's own behaviour written as these decisions (plus variants, so imitation data is varied).
Pure Python: no game needed, tested in tests/test_sc2_commander.py.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

DECIDE_EVERY = 4.0  # game seconds
MACRO = ("workers", "expand", "tech", "army", "save")
ARMY = ("voidray", "carrier", "stalker", "immortal", "colossus", "mix")
STANCE = ("defend", "harass", "attack_army", "attack_base", "retreat")
GRID = 4  # target regions: GRID x GRID
HEADS = {
    "macro": len(MACRO),
    "army": len(ARMY),
    "stance": len(STANCE),
    "target": GRID * GRID,
}


@dataclass(frozen=True)
class Decision:
    macro: str
    army: str
    stance: str
    target: int  # 0 .. GRID*GRID-1

    def indices(self) -> dict:
        return {"macro": MACRO.index(self.macro), "army": ARMY.index(self.army),
                "stance": STANCE.index(self.stance), "target": self.target}  # fmt: skip

    @staticmethod
    def from_indices(ix: dict) -> "Decision":
        return Decision(
            MACRO[ix["macro"]],
            ARMY[ix["army"]],
            STANCE[ix["stance"]],
            int(ix["target"]),
        )

    def to_dict(self) -> dict:
        return asdict(self)


def region_of(x: float, y: float, w: float, h: float) -> int:
    """Map position -> region index (row-major, 4 x 4)."""
    cx = min(GRID - 1, max(0, int(x / max(w, 1e-6) * GRID)))
    cy = min(GRID - 1, max(0, int(y / max(h, 1e-6) * GRID)))
    return cy * GRID + cx


def region_center(i: int, w: float, h: float) -> tuple:
    cy, cx = divmod(int(i), GRID)
    return ((cx + 0.5) * w / GRID, (cy + 0.5) * h / GRID)


# Teacher variants: Skyfleet as frozen ("skyfleet") plus versions that vary the plan, for richer imitation data.
VARIANTS = {
    "skyfleet": {
        "attack_at": 8,
        "army": "voidray",
        "third_base_at": 420,
        "workers_per_base": 22,
    },
    "early_push": {
        "attack_at": 6,
        "army": "voidray",
        "third_base_at": 480,
        "workers_per_base": 20,
    },
    "greedy": {
        "attack_at": 12,
        "army": "voidray",
        "third_base_at": 330,
        "workers_per_base": 22,
    },
    "carriers": {
        "attack_at": 6,
        "army": "carrier",
        "third_base_at": 420,
        "workers_per_base": 22,
    },
    "ground_mix": {
        "attack_at": 10,
        "army": "mix",
        "third_base_at": 420,
        "workers_per_base": 22,
    },
}


def teacher(snap: dict, variant: str = "skyfleet") -> Decision:
    """Skyfleet's plan as a decision (the same rules as devtools/sc2/bots.py, made explicit)."""
    v = VARIANTS[variant]
    bases = snap["bases"]
    workers_wanted = min(v["workers_per_base"] * max(1, bases), 66)
    bases_wanted = 2 if snap["time"] < v["third_base_at"] else 3
    if snap["workers"] < workers_wanted and snap["workers"] < 30:
        macro = "workers"
    elif bases < bases_wanted and not snap.get("expanding"):
        macro = "expand"
    elif snap["production"] < min(1 + bases, 4):
        macro = "tech"
    elif snap["workers"] < workers_wanted:
        macro = "workers"
    else:
        macro = "army"
    fleet = snap["army_count"].get(v["army"] if v["army"] != "mix" else "voidray", 0)
    if v["army"] == "mix":
        fleet += snap["army_count"].get("stalker", 0) // 2
    if snap["threat_near_base"]:
        stance = "defend"
    elif fleet >= v["attack_at"] or (snap["supply_used"] > 180 and fleet):
        stance = "attack_army" if snap["enemy_army_seen"] else "attack_base"
    else:
        stance = "defend"
    target = snap.get("enemy_region", snap.get("enemy_start_region", 0))
    return Decision(macro, v["army"], stance, int(target))
