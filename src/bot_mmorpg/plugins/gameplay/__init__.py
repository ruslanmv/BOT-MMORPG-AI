"""Gameplay adapters (G04): one small interface for controllers that play FREE,
OFFLINE test games through the game's own API.

Only games on :data:`adapter.ALLOWED_OFFLINE_GAMES` may be driven, each in a local
process started by us. Nothing here touches commercial games, online play, consoles,
capture cards or another process's memory; those stay observation-only
(see ``platform_bridge``).
"""

from .adapter import (  # noqa: F401
    ADAPTER_VERSION,
    ALLOWED_OFFLINE_GAMES,
    ActionSpec,
    AdapterError,
    ControlLoop,
    EventRecorder,
    GameAdapter,
    Observation,
)
