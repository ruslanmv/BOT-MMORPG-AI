"""Decide which learning mode a platform/connector/game combination allows.

Three learning modes (docs/autoteach-platform-bridge.md):

A. ``visual_only``: learn scene/HUD recognition from approved footage. No
   action policy is claimed.
B. ``human_demonstration``: genuine synchronized human action telemetry from
   a *verified* permitted interface. HDMI never qualifies.
C. ``simulator_teacher``: AI teacher demonstrations inside the isolated
   research simulator only.

``console_control`` is never allowed (HDMI carries no control channel). There is no online-game restriction
(owner, 2026-12-24: the app works with every game, local or online, on the player's own PC). Missing
capability blocks action learning but leaves visual learning available.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .capabilities import Capability, CapabilityRecord
from .platform_profiles import get_connector, get_game


class LearningMode(str, Enum):
    VISUAL_ONLY = "visual_only"
    HUMAN_DEMONSTRATION = "human_demonstration"
    SIMULATOR_TEACHER = "simulator_teacher"


ALWAYS_DENIED = {
    "console_control": "Console control is not available in this plugin.",
}


@dataclass
class SessionDecision:
    allowed: bool
    mode: str
    reasons: list[str] = field(default_factory=list)
    available_modes: list[str] = field(default_factory=list)
    capability_record: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "mode": self.mode,
            "reasons": list(self.reasons),
            "available_modes": list(self.available_modes),
            "capability_record": self.capability_record,
        }


def _mode_blockers(mode: str, record: CapabilityRecord, platform_id: str) -> list[str]:
    out: list[str] = []
    if mode in ALWAYS_DENIED:
        return [ALWAYS_DENIED[mode]]
    if not record.allows(Capability.VIDEO):
        out.append("Connector provides no usable video.")
    if not record.allows(Capability.OBSERVATION_PERMITTED):
        out.append("Observation is not permitted for this connector.")
    if mode == LearningMode.HUMAN_DEMONSTRATION.value:
        if not record.allows(Capability.HUMAN_ACTION_TELEMETRY):
            ev = record.evidence.get(Capability.HUMAN_ACTION_TELEMETRY, "")
            out.append(
                "Genuine human action telemetry is not verified for this connector"
                + (f" ({ev})" if ev else "")
                + ". Action labels will not be inferred from video."
            )
    elif mode == LearningMode.SIMULATOR_TEACHER.value:
        if platform_id != "research_sim":
            out.append(
                "AI teacher demonstrations run only in the isolated research simulator."
            )
        elif not record.allows(Capability.SIMULATOR_INTERACTION):
            out.append("Simulator interaction not verified yet (run preflight).")
    elif mode != LearningMode.VISUAL_ONLY.value:
        out.append(f"Unknown learning mode: {mode!r}.")
    return out


def decide_session(
    game_id: str,
    platform_id: str,
    connector_id: str,
    mode: str,
    record: CapabilityRecord | None = None,
) -> SessionDecision:
    """Fail-closed decision for one requested session."""
    reasons: list[str] = []
    game = get_game(game_id)
    conn = get_connector(connector_id)
    if game is None:
        return SessionDecision(False, mode, [f"Unknown game: {game_id!r}."])
    if conn is None:
        return SessionDecision(False, mode, [f"Unknown connector: {connector_id!r}."])
    if conn.platform_id != platform_id:
        return SessionDecision(
            False,
            mode,
            [f"Connector {connector_id} does not serve platform {platform_id}."],
        )
    if platform_id in game.blocked_platforms:
        return SessionDecision(False, mode, [game.blocked_platforms[platform_id]])
    if platform_id not in game.platforms:
        return SessionDecision(
            False, mode, [f"{game.name} is not offered on {platform_id}."]
        )

    rec = record or conn.capabilities
    if rec.connector_id != connector_id:
        return SessionDecision(
            False, mode, ["Capability record belongs to another connector."]
        )

    if mode in game.prohibited_modes or mode not in game.permitted_modes:
        reasons.append(
            ALWAYS_DENIED.get(mode)
            or f"Mode {mode!r} is not permitted for {game.name}."
        )
    reasons.extend(
        r for r in _mode_blockers(mode, rec, platform_id) if r not in reasons
    )

    available = [
        m
        for m in game.permitted_modes
        if m not in game.prohibited_modes and not _mode_blockers(m, rec, platform_id)
    ]
    return SessionDecision(
        allowed=not reasons,
        mode=mode,
        reasons=reasons,
        available_modes=available,
        capability_record=rec.to_dict(),
    )
