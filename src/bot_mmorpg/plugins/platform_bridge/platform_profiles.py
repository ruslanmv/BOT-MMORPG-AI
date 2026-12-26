"""Built-in platforms, capture connectors and game profiles.

Everything here is *declared* design knowledge, not a test result. The UI
shows a capability as "verified" only after a probe on the user's machine
(see :mod:`.frame_source` and :func:`..ai_training.preflight.run_preflight`).

Hard rules encoded here (docs/autoteach-platform-bridge.md):

- HDMI capture (PS5, Switch, Switch 2) carries video and audio only. It is
  *never* a source of controller telemetry and never a control channel.
- Official remote-play clients are observation sources. They do not
  establish a supported training or control API.
- No connector grants console control.
- Online / multiplayer modes are not offered for any learning mode.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .capabilities import Capability as C
from .capabilities import CapabilityRecord
from .capabilities import CapState as S

HDMI_NO_TELEMETRY = (
    "HDMI carries video/audio only; it provides no controller events, "
    "action labels or control channel."
)
NO_CONSOLE_CONTROL = "No console control API is used or assumed by this plugin."


@dataclass(frozen=True)
class Platform:
    platform_id: str
    name: str
    notes: str = ""


@dataclass(frozen=True)
class Connector:
    connector_id: str
    platform_id: str
    name: str
    source_kind: str  # "uvc_capture" | "window_capture" | "simulator"
    setup: tuple[str, ...]
    capabilities: CapabilityRecord
    references: tuple[str, ...] = ()


@dataclass(frozen=True)
class GameProfile:
    game_id: str
    name: str
    # platform_id -> human-readable mode/status for that platform
    platforms: dict[str, str]
    # platform_id -> reason the platform is blocked for this game
    blocked_platforms: dict[str, str] = field(default_factory=dict)
    permitted_modes: tuple[str, ...] = ("visual_only",)
    prohibited_modes: tuple[
        str, ...
    ] = ()  # owner, 2026-12-24: no online-game restriction in the product
    label_schema: str = "none"
    status: str = "unverified"
    notes: str = ""


PLATFORMS: dict[str, Platform] = {
    p.platform_id: p
    for p in (
        Platform("ps5", "PlayStation 5"),
        Platform(
            "switch", "Nintendo Switch / Switch OLED", "Switch Lite has no TV output."
        ),
        Platform("switch2", "Nintendo Switch 2"),
        Platform("steam_pc", "Steam / PC"),
        Platform("research_sim", "Research simulator (isolated, offline)"),
    )
}


def _rec(connector_id: str, platform_id: str, states, evidence=None, restrictions=()):
    return CapabilityRecord(
        connector_id=connector_id,
        platform_id=platform_id,
        states=states,
        evidence=evidence or {},
        restrictions=tuple(restrictions),
    )


def _hdmi_connector(cid: str, pid: str, name: str, setup, refs) -> Connector:
    return Connector(
        connector_id=cid,
        platform_id=pid,
        name=name,
        source_kind="uvc_capture",
        setup=tuple(setup),
        references=tuple(refs),
        capabilities=_rec(
            cid,
            pid,
            {
                C.VIDEO: S.DECLARED,
                C.AUDIO: S.DECLARED,
                C.OBSERVATION_PERMITTED: S.DECLARED,
                C.HUMAN_ACTION_TELEMETRY: S.UNAVAILABLE,
                C.SIMULATOR_INTERACTION: S.UNAVAILABLE,
                C.CONSOLE_CONTROL: S.UNAVAILABLE,
            },
            {
                C.HUMAN_ACTION_TELEMETRY: HDMI_NO_TELEMETRY,
                C.CONSOLE_CONTROL: NO_CONSOLE_CONTROL,
            },
            restrictions=(
                "Open the capture device in one place only (this app OR OBS, not both).",
                "Content the console protects is not captured; no protection is bypassed.",
                "Story / offline modes only; no online multiplayer.",
            ),
        ),
    )


def _window_connector(
    cid: str, pid: str, name: str, setup, refs, telemetry
) -> Connector:
    return Connector(
        connector_id=cid,
        platform_id=pid,
        name=name,
        source_kind="window_capture",
        setup=tuple(setup),
        references=tuple(refs),
        capabilities=_rec(
            cid,
            pid,
            {
                C.VIDEO: S.DECLARED,
                C.AUDIO: S.UNKNOWN,
                C.OBSERVATION_PERMITTED: S.DECLARED,
                C.HUMAN_ACTION_TELEMETRY: telemetry[0],
                C.SIMULATOR_INTERACTION: S.UNAVAILABLE,
                C.CONSOLE_CONTROL: S.UNAVAILABLE,
            },
            {
                C.HUMAN_ACTION_TELEMETRY: telemetry[1],
                C.CONSOLE_CONTROL: NO_CONSOLE_CONTROL,
            },
            restrictions=(
                "User selects the window explicitly; nothing else on screen is captured.",
                "The user plays; this app never sends input to the game window.",
            ),
        ),
    )


_CONNECTOR_LIST: list[Connector] = [
    _hdmi_connector(
        "ps5_elgato_hdmi",
        "ps5",
        "PS5 via Elgato HDMI capture",
        (
            "PS5 HDMI OUT -> capture card HDMI IN",
            "Capture card HDMI OUT (passthrough) -> TV",
            "Capture card USB -> PC",
        ),
        ("https://help.elgato.com/", "https://obsproject.com/kb/video-capture-sources"),
    ),
    _window_connector(
        "ps5_remote_play_window",
        "ps5",
        "PS5 via official PS Remote Play window",
        (
            "Install the official PS Remote Play app (Windows/Mac)",
            "Start Remote Play to your own PS5 and play normally",
            "Select the Remote Play window as the capture source",
        ),
        (
            "https://www.playstation.com/en-us/support/games/playstation-remote-play-on-pc-and-mac/",
        ),
        (
            S.UNKNOWN,
            "No documented controller-telemetry API for Remote Play; not used.",
        ),
    ),
    _hdmi_connector(
        "switch_dock_hdmi",
        "switch",
        "Switch / Switch OLED dock via HDMI capture",
        (
            "Dock HDMI OUT -> capture card HDMI IN -> TV passthrough",
            "Capture card USB -> PC",
        ),
        ("https://en-americas-support.nintendo.com/app/answers/detail/a_id/47229/",),
    ),
    _hdmi_connector(
        "switch2_dock_hdmi",
        "switch2",
        "Switch 2 dock via HDMI capture",
        (
            "Use the Switch 2 dock, cable and power supply",
            "Dock HDMI OUT -> capture card HDMI IN -> TV passthrough",
            "Capture card USB -> PC",
        ),
        (
            "https://en-americas-support.nintendo.com/app/answers/detail/a_id/68210/c/898",
        ),
    ),
    _window_connector(
        "steam_pc_window",
        "steam_pc",
        "Steam / PC game window (existing screen capture)",
        (
            "Run the game windowed or borderless",
            "Select the game window as the capture source",
        ),
        (),
        (
            S.DECLARED,
            (
                "The existing Teach recorder logs local keyboard/gamepad while the user plays; "
                "verify per game before use as labels."
            ),
        ),
    ),
    _window_connector(
        "steam_remote_play_window",
        "steam_pc",
        "Steam Remote Play / Steam Link client window",
        (
            "Stream from your own PC with the official client",
            "Select the client window",
        ),
        ("https://store.steampowered.com/remoteplay",),
        (
            S.UNKNOWN,
            "Remote client input is not a documented telemetry source; not used.",
        ),
    ),
    Connector(
        connector_id="research_simulator",
        platform_id="research_sim",
        name="CourierGrid research simulator (in-process)",
        source_kind="simulator",
        setup=("No hardware. Runs offline inside this app.",),
        capabilities=_rec(
            "research_simulator",
            "research_sim",
            {
                C.VIDEO: S.DECLARED,
                C.AUDIO: S.UNAVAILABLE,
                C.OBSERVATION_PERMITTED: S.DECLARED,
                C.HUMAN_ACTION_TELEMETRY: S.UNAVAILABLE,
                # Declared here; run_preflight() probes reset/step and only
                # then marks it verified for the session.
                C.SIMULATOR_INTERACTION: S.DECLARED,
                C.CONSOLE_CONTROL: S.UNAVAILABLE,
            },
            {C.CONSOLE_CONTROL: NO_CONSOLE_CONTROL},
            restrictions=("Bounded episodes and steps; documented 5-action space.",),
        ),
    ),
]

CONNECTORS: dict[str, Connector] = {c.connector_id: c for c in _CONNECTOR_LIST}


def _not_released(game_id: str) -> dict[str, str]:
    """Platforms a game is not out on yet: data in game_profiles/permissions.json ("not_released_on"), not code.
    Edit that file (or your own permissions file) when a release is verified."""
    from bot_mmorpg.config import game_permissions

    try:
        return dict(
            game_permissions.load()["games"].get(game_id, {}).get("not_released_on", {})
        )
    except (OSError, ValueError):
        return {}


GAMES: dict[str, GameProfile] = {
    g.game_id: g
    for g in (
        GameProfile(
            game_id="autoteach_courier",
            name="CourierGrid (research simulator)",
            platforms={"research_sim": "Single-agent offline research task"},
            permitted_modes=("visual_only", "simulator_teacher"),
            label_schema="courier_actions_v1",
            status="supported",
            notes="Authorized isolated simulator used to prove teacher-student learning first.",
        ),
        GameProfile(
            game_id="gta_v",
            name="Grand Theft Auto V (Story Mode)",
            platforms={"ps5": "Story Mode", "steam_pc": "Story Mode"},
            permitted_modes=("visual_only", "human_demonstration"),
            prohibited_modes=(
                "simulator_teacher",  # technical: there is no GTA simulator to teach from
                "console_control",  # technical: HDMI carries no control channel
            ),
            notes="Initial real-game title. Observation and visual learning first; "
            "no GTA V restriction in the product (owner, 2026-12-24).",
        ),
        GameProfile(
            game_id="gta_vi",
            name="Grand Theft Auto VI",
            platforms={"ps5": "Single-player"},
            blocked_platforms=_not_released("gta_vi"),
            permitted_modes=("visual_only",),
            prohibited_modes=(
                "simulator_teacher",
                "console_control",
                "human_demonstration",  # technical: PS5 only for now, and HDMI has no controller buttons
            ),
            notes="After GTA V and the simulator gates. PS5 capture/visual learning only "
            "until recorded human action data is permitted and verified.",
        ),
        GameProfile(
            game_id="custom",
            name="Other game (visual learning only)",
            platforms={
                pid: "User-specified"
                for pid in ("ps5", "switch", "switch2", "steam_pc")
            },
            permitted_modes=("visual_only",),
            notes="Choose a title actually available on the platform.",
        ),
    )
}


def get_platform(pid: str) -> Platform | None:
    return PLATFORMS.get(pid)


def get_connector(cid: str) -> Connector | None:
    return CONNECTORS.get(cid)


def get_game(gid: str) -> GameProfile | None:
    return GAMES.get(gid)


def public_catalog() -> dict[str, Any]:
    """JSON view for the Premium wizard."""
    return {
        "platforms": [
            {
                "platform_id": p.platform_id,
                "name": p.name,
                "notes": p.notes,
                "connectors": [
                    c.connector_id
                    for c in _CONNECTOR_LIST
                    if c.platform_id == p.platform_id
                ],
            }
            for p in PLATFORMS.values()
        ],
        "connectors": [
            {
                "connector_id": c.connector_id,
                "platform_id": c.platform_id,
                "name": c.name,
                "source_kind": c.source_kind,
                "setup": list(c.setup),
                "references": list(c.references),
                **c.capabilities.to_dict(),
            }
            for c in _CONNECTOR_LIST
        ],
        "games": [
            {
                "game_id": g.game_id,
                "name": g.name,
                "platforms": g.platforms,
                "blocked_platforms": g.blocked_platforms,
                "permitted_modes": list(g.permitted_modes),
                "prohibited_modes": list(g.prohibited_modes),
                "status": g.status,
                "notes": g.notes,
            }
            for g in GAMES.values()
        ],
    }
