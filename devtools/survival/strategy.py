"""Hit by an enemy: fight or run? The owner's rule (2026-12-27): fight when there is a good chance to survive, otherwise get away.

It never starts a fight; it only answers one. The decision uses the enemy's level (written over its bar), how many there are, the own
level, and what earlier fights really cost. Anything unknown means run. When running fails, ``leave.py`` fights as the last resort.
"""

from __future__ import annotations

import json
from pathlib import Path

KEEP = 0.4  # so much health must be left after the fight, by the careful guess
MOST, FAR_ABOVE = 2, 8  # never on purpose against more enemies, or against one so many levels above


class Book:
    """What the own fights cost: one line per fight. The guess is always the worst of the similar ones, never the average."""

    def __init__(self, path=None):
        self.path, self.rows = Path(path) if path else None, []
        if self.path and self.path.exists():
            self.rows = [json.loads(x) for x in self.path.read_text().splitlines() if x.strip()]

    def add(self, gap, enemies: int, lost: float, won: bool, **more) -> None:
        row = {"gap": gap, "enemies": enemies, "lost": round(max(0.0, lost), 3), "won": bool(won), **more}
        self.rows.append(row)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(row) + "\n")

    def cost(self, gap: int) -> float:
        """Health one enemy costs, 0..1. Below five similar fights the first guess counts too."""
        near = [r for r in self.rows if r["gap"] is not None and abs(r["gap"] - gap) <= 4][-10:]
        real = [r["lost"] / max(1, r["enemies"]) if r["won"] else max(0.5, r["lost"]) for r in near]
        guess = min(1.0, 0.15 + 0.03 * max(0, gap))
        return max(real + ([guess] if len(real) < 5 else []))


def decide(level, mine, enemies: int, book: Book) -> tuple:
    """("fight" or "run", why, the health the fighter needs at least)"""
    if not enemies:
        return "run", "no enemy in sight", 1.0
    if enemies > MOST:
        return "run", f"{enemies} enemies", 1.0
    if level is None or not mine:
        return "run", "the enemy's level is not known", 1.0
    gap = level - mine
    if gap > FAR_ABOVE:
        return "run", f"level {level} is far above {mine}", 1.0
    need = KEEP + enemies * book.cost(gap)
    if need > 1.0:
        return "run", f"level {level}: such fights cost too much", 1.0
    return "fight", f"level {level} against {mine}, {enemies} in sight", round(need, 2)
