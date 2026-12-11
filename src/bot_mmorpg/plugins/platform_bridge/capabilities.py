"""Capability records for platform connectors.

A capability has one of four states:

- ``verified``: an actual probe or test on this machine established it.
- ``declared``: documented by the platform/connector design but not probed
  here yet (e.g. "an Elgato card delivers video over UVC").
- ``unknown``: nobody has established it either way.
- ``unavailable``: known not to exist (e.g. HDMI carries no controller input).

Privileged capabilities -- anything that would let the plugin learn actions
or execute them -- are granted only in the ``verified`` state. ``declared``
and ``unknown`` are treated as *false* for those. This is the "unknown is
false" rule from docs/autoteach-platform-bridge.md.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


class Capability(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"
    OBSERVATION_PERMITTED = "observation_permitted"
    HUMAN_ACTION_TELEMETRY = "human_action_telemetry"
    SIMULATOR_INTERACTION = "simulator_interaction"
    # No connector in this codebase grants this. It exists so the UI and the
    # policy can say explicitly "console control: unavailable".
    CONSOLE_CONTROL = "console_control"


class CapState(str, Enum):
    VERIFIED = "verified"
    DECLARED = "declared"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"


PRIVILEGED_CAPABILITIES = frozenset(
    {
        Capability.HUMAN_ACTION_TELEMETRY,
        Capability.SIMULATOR_INTERACTION,
        Capability.CONSOLE_CONTROL,
    }
)


@dataclass(frozen=True)
class CapabilityRecord:
    """What one connector can do for one platform/game, with evidence."""

    connector_id: str
    platform_id: str
    states: Mapping[Capability, CapState]
    evidence: Mapping[Capability, str] = field(default_factory=dict)
    restrictions: tuple = ()
    verified_at: float | None = None

    def state(self, cap: Capability) -> CapState:
        return self.states.get(cap, CapState.UNKNOWN)

    def allows(self, cap: Capability) -> bool:
        """True only when the capability may be relied on.

        Privileged capabilities need ``verified``. Non-privileged ones
        (video, audio, observation) may proceed on ``declared`` so the user
        can *try* a capture source; the frame source health check is then
        the actual verification.
        """
        st = self.state(cap)
        if cap == Capability.CONSOLE_CONTROL:
            return False  # never granted by this plugin
        if cap in PRIVILEGED_CAPABILITIES:
            return st == CapState.VERIFIED
        return st in (CapState.VERIFIED, CapState.DECLARED)

    def with_verified(self, cap: Capability, evidence: str) -> CapabilityRecord:
        """Return a copy recording a successful probe of ``cap``.

        Console control can never be marked verified here.
        """
        if cap == Capability.CONSOLE_CONTROL:
            raise ValueError("console_control cannot be verified by this plugin")
        states = dict(self.states)
        states[cap] = CapState.VERIFIED
        ev = dict(self.evidence)
        ev[cap] = evidence
        return CapabilityRecord(
            connector_id=self.connector_id,
            platform_id=self.platform_id,
            states=states,
            evidence=ev,
            restrictions=self.restrictions,
            verified_at=time.time(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "connector_id": self.connector_id,
            "platform_id": self.platform_id,
            "capabilities": {
                c.value: {
                    "state": self.state(c).value,
                    "allowed": self.allows(c),
                    "evidence": self.evidence.get(c, ""),
                }
                for c in Capability
            },
            "restrictions": list(self.restrictions),
            "verified_at": self.verified_at,
        }
