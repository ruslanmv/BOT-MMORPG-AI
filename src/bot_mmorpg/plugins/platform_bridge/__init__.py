"""Platform Bridge: capability negotiation, frame sources and simulator.

Real platforms (PS5, Switch, Switch 2, Steam/PC) are observation-only
connectors. Nothing here sends input to a console, PC game or physical
device. The only interface that executes actions is the isolated research
simulator in :mod:`.simulator`.
"""

from .capabilities import PRIVILEGED_CAPABILITIES, Capability, CapabilityRecord
from .platform_profiles import (
    CONNECTORS,
    GAMES,
    PLATFORMS,
    get_connector,
    get_game,
    get_platform,
    public_catalog,
)
from .session_policy import LearningMode, SessionDecision, decide_session

__all__ = [
    "CONNECTORS",
    "GAMES",
    "PLATFORMS",
    "PRIVILEGED_CAPABILITIES",
    "Capability",
    "CapabilityRecord",
    "LearningMode",
    "SessionDecision",
    "decide_session",
    "get_connector",
    "get_game",
    "get_platform",
    "public_catalog",
]
