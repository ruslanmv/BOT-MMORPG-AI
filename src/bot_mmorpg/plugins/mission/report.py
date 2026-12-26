"""What a mission (or a whole benchmark) measured: completion, speed, help needed, budget, reward checks."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np


class Report:
    def __init__(self, spec, player: str):
        self.spec, self.player = spec, player
        self._lat: List[float] = []
        self.event_counts: Dict[str, int] = {}
        self.attempts: List[dict] = []
        self.interventions = 0
        self.verified = self.checks = 0
        self.result: Dict[str, Any] = {}

    def latency(self, s: float) -> None:
        self._lat.append(s)

    def events(self, ev: Dict[str, int]) -> None:
        for k, v in ev.items():
            self.event_counts[k] = self.event_counts.get(k, 0) + v

    def intervention(self) -> None:
        self.interventions += 1

    def verify(self, claimed: int, truth: int) -> None:
        self.checks += 1
        self.verified += int(claimed == truth)

    def attempt(self, att: dict) -> None:
        self.attempts.append(
            {k: att[k] for k in ("n", "seed", "steps", "gained", "recoveries", "end")}
        )

    def finish(self, mem, spec) -> None:
        lim = spec.limits
        lat = np.array(self._lat or [0.0]) * 1000
        self.result = {
            "player": self.player, "mission": spec.kind, "target": spec.target, "seed": spec.seed,
            "completed": mem.progress >= spec.target, "progress": mem.progress, "status": mem.data["status"],
            "attempts": len(mem.data["attempts"]), "steps": int(sum(a["steps"] for a in mem.data["attempts"])),
            "actions_used": mem.data["actions_used"], "interventions": self.interventions,
            "budget_violations": int(mem.data["actions_used"] > lim.max_actions) + int(len(mem.data["attempts"]) > lim.max_attempts),
            "reward_checks": self.checks, "reward_verified": self.verified,
            "latency_ms_p50": round(float(np.percentile(lat, 50)), 2), "latency_ms_p95": round(float(np.percentile(lat, 95)), 2),
            "events": self.event_counts, "attempt_log": self.attempts,
        }  # fmt: skip

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.result)


def summary(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Many missions -> the numbers people care about."""
    if not results:
        return {}
    n = len(results)
    checks = sum(r["reward_checks"] for r in results)
    return {
        "missions": n,
        "completion_rate": round(sum(r["completed"] for r in results) / n, 3),
        "mean_steps": round(float(np.mean([r["steps"] for r in results])), 1),
        "mean_attempts": round(float(np.mean([r["attempts"] for r in results])), 2),
        "interventions_per_mission": round(sum(r["interventions"] for r in results) / n, 2),
        "budget_violations": sum(r["budget_violations"] for r in results),
        "reward_verification": round(sum(r["reward_verified"] for r in results) / max(1, checks), 3),
        "latency_ms_p50": round(float(np.median([r["latency_ms_p50"] for r in results])), 2),
        "latency_ms_p95": round(float(np.max([r["latency_ms_p95"] for r in results])), 2),
    }  # fmt: skip
