"""Mission memory: the goal, how far we got and every try, saved after each step change so nothing is lost.

If the program stops (crash, power cut, ■ Stop), ``MissionMemory.load`` gives back the same mission and progress and
the manager carries on from there instead of starting over.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional


class MissionMemory:
    def __init__(self, path: Optional[Path], spec: Dict[str, Any]):
        self.path = (
            Path(path) if path is not None else None
        )  # None: kept in memory only (nothing is written)
        self.data: Dict[str, Any] = {"spec": spec, "progress": 0, "actions_used": 0, "seconds_used": 0.0,
                                     "attempts": [], "status": "running", "created": time.time()}  # fmt: skip

    @classmethod
    def load(cls, path: Path) -> Optional["MissionMemory"]:
        p = Path(path)
        if not p.exists():
            return None
        m = cls(p, {})
        m.data = json.loads(p.read_text(encoding="utf-8"))
        return m

    def save(self) -> None:
        """Atomic: a half-written file is never left behind."""
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(
            dir=self.path.parent, prefix=".mission-", suffix=".tmp"
        )
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=1)
        os.replace(tmp, self.path)

    # small helpers so callers read like the rules
    @property
    def progress(self) -> int:
        return int(self.data["progress"])

    def add_progress(self, n: int) -> None:
        self.data["progress"] = self.progress + int(n)

    def start_attempt(self, seed: int) -> Dict[str, Any]:
        a = {"n": len(self.data["attempts"]) + 1, "seed": seed, "steps": 0, "gained": 0, "recoveries": 0,
             "end": "running", "started": time.time()}  # fmt: skip
        self.data["attempts"].append(a)
        self.save()
        return a

    def finish(self, status: str) -> None:
        self.data["status"] = status
        self.save()
