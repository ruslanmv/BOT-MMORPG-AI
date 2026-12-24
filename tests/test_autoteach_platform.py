"""Premium AutoTeach: platform bridge capabilities, policy, frame sources, simulator."""

import numpy as np
import pytest

from bot_mmorpg.plugins.platform_bridge import frame_source as fs
from bot_mmorpg.plugins.platform_bridge.capabilities import Capability, CapState
from bot_mmorpg.plugins.platform_bridge.platform_profiles import (
    CONNECTORS,
    GAMES,
    public_catalog,
)
from bot_mmorpg.plugins.platform_bridge.session_policy import decide_session
from bot_mmorpg.plugins.platform_bridge.simulator import (
    ACTIONS,
    CourierGrid,
    oracle_action,
    probe,
)

HDMI = ("ps5_elgato_hdmi", "switch_dock_hdmi", "switch2_dock_hdmi")


@pytest.mark.parametrize("cid", HDMI)
def test_hdmi_never_provides_telemetry_or_control(cid):
    rec = CONNECTORS[cid].capabilities
    assert rec.state(Capability.HUMAN_ACTION_TELEMETRY) == CapState.UNAVAILABLE
    assert not rec.allows(Capability.HUMAN_ACTION_TELEMETRY)
    assert not rec.allows(Capability.CONSOLE_CONTROL)
    assert "HDMI" in rec.evidence[Capability.HUMAN_ACTION_TELEMETRY]
    assert rec.allows(Capability.VIDEO)  # declared video may be *tried*


def test_no_connector_grants_console_control():
    for c in CONNECTORS.values():
        assert not c.capabilities.allows(Capability.CONSOLE_CONTROL)
    with pytest.raises(ValueError):
        CONNECTORS["research_simulator"].capabilities.with_verified(
            Capability.CONSOLE_CONTROL, "x"
        )


def test_privileged_capability_requires_verified():
    rec = CONNECTORS["steam_pc_window"].capabilities
    assert rec.state(Capability.HUMAN_ACTION_TELEMETRY) == CapState.DECLARED
    assert not rec.allows(Capability.HUMAN_ACTION_TELEMETRY)  # declared is not enough
    assert rec.with_verified(Capability.HUMAN_ACTION_TELEMETRY, "probe").allows(
        Capability.HUMAN_ACTION_TELEMETRY
    )


def test_gta_v_ps5_visual_allowed_but_action_learning_blocked():
    ok = decide_session("gta_v", "ps5", "ps5_elgato_hdmi", "visual_only")
    assert ok.allowed and ok.available_modes == ["visual_only"]
    demo = decide_session("gta_v", "ps5", "ps5_elgato_hdmi", "human_demonstration")
    assert not demo.allowed
    assert any("telemetry" in r for r in demo.reasons)
    sim = decide_session("gta_v", "ps5", "ps5_elgato_hdmi", "simulator_teacher")
    assert not sim.allowed


def test_console_control_always_denied():
    """HDMI carries picture and sound only: console control is never granted (technical, not a game rule)."""
    for gid, g in GAMES.items():
        for pid in g.platforms:
            cid = next(c for c, v in CONNECTORS.items() if v.platform_id == pid)
            assert not decide_session(gid, pid, cid, "console_control").allowed


def test_no_online_game_restriction_in_the_product():
    """Owner, 2026-12-24: the app works with every game, local or online (GTA V included), on the player's own PC."""
    from bot_mmorpg.plugins.platform_bridge import session_policy

    assert "online_multiplayer" not in session_policy.ALWAYS_DENIED
    for g in GAMES.values():
        assert "online_multiplayer" not in g.prohibited_modes, g.game_id
    assert (
        "Online/multiplayer automation is prohibited"
        not in session_policy.__doc__ + str(session_policy.ALWAYS_DENIED)
    )


def test_gta_vi_steam_blocked_and_switch_has_no_gta():
    d = decide_session("gta_vi", "steam_pc", "steam_pc_window", "visual_only")
    assert not d.allowed and "Steam" in d.reasons[0]
    assert not decide_session(
        "gta_v", "switch", "switch_dock_hdmi", "visual_only"
    ).allowed
    assert decide_session(
        "custom", "switch2", "switch2_dock_hdmi", "visual_only"
    ).allowed


def test_connector_platform_mismatch_and_unknowns():
    assert not decide_session("gta_v", "ps5", "steam_pc_window", "visual_only").allowed
    assert not decide_session("nope", "ps5", "ps5_elgato_hdmi", "visual_only").allowed
    assert not decide_session("gta_v", "ps5", "nope", "visual_only").allowed


def test_simulator_teacher_needs_verified_probe():
    before = decide_session(
        "autoteach_courier", "research_sim", "research_simulator", "simulator_teacher"
    )
    assert not before.allowed and "preflight" in before.reasons[0]
    rec = CONNECTORS["research_simulator"].capabilities.with_verified(
        Capability.SIMULATOR_INTERACTION, "probe"
    )
    after = decide_session(
        "autoteach_courier",
        "research_sim",
        "research_simulator",
        "simulator_teacher",
        rec,
    )
    assert after.allowed


def test_catalog_is_json_ready():
    import json

    cat = public_catalog()
    json.dumps(cat)
    assert {p["platform_id"] for p in cat["platforms"]} >= {
        "ps5",
        "switch",
        "switch2",
        "steam_pc",
        "research_sim",
    }


# ---- frame sources --------------------------------------------------------


def test_health_detects_black_frozen_resolution_and_disconnect():
    assert not fs.check_source(fs.SyntheticFrameSource(mode="black"), 20).healthy
    frozen = fs.check_source(fs.SyntheticFrameSource(mode="frozen"), 40)
    assert frozen.stale and not frozen.healthy
    ok = fs.check_source(fs.SyntheticFrameSource(mode="moving"), 40)
    assert ok.healthy and ok.frames == 40
    gone = fs.check_source(fs.SyntheticFrameSource(n_frames=3), 10)
    assert gone.disconnected and not gone.healthy

    h = fs.FrameHealth()
    h.observe(fs.Frame(np.full((10, 10, 3), 50, np.uint8), 0.0, 0))
    h.observe(fs.Frame(np.full((12, 10, 3), 60, np.uint8), 0.1, 1))
    assert h.report.resolution_changes == 1 and not h.report.healthy


class _FakeCap:
    def __init__(self, idx, frames=5):
        self.idx, self.n, self.released = idx, frames, False

    def isOpened(self):
        return True

    def read(self):
        if self.n <= 0:
            return False, None
        self.n -= 1
        img = np.zeros((4, 4, 3), np.uint8)
        img[..., 0] = 200 + self.n  # BGR blue channel
        return True, img

    def release(self):
        self.released = True


def test_uvc_source_is_read_only_rgb_and_exclusive():
    caps = []

    def opener(i):
        caps.append(_FakeCap(i))
        return caps[-1]

    src = fs.UVCCaptureSource(0, owner="premium", opener=opener)
    with src:
        f = src.read()
        assert f.image[0, 0, 2] >= 200 and f.image[0, 0, 0] == 0  # BGR -> RGB
        with pytest.raises(fs.DeviceBusyError):
            fs.UVCCaptureSource(0, owner="teach", opener=opener).open()
    assert caps[0].released
    # released: another owner may now open it
    other = fs.UVCCaptureSource(0, owner="teach", opener=opener)
    other.open()
    other.close()
    with pytest.raises(ValueError):
        fs.UVCCaptureSource(-1)


def test_read_requires_open():
    with pytest.raises(fs.CaptureError):
        fs.SyntheticFrameSource().read()


# ---- simulator ------------------------------------------------------------


def test_simulator_deterministic_bounded_and_probe():
    a, b = CourierGrid(), CourierGrid()
    assert np.array_equal(a.reset(7), b.reset(7))
    assert a.seed == 7
    with pytest.raises(ValueError):
        a.step(99)
    for _ in range(a.cfg.max_steps):
        if a.done:
            break
        a.step(4)
    assert a.done and a.steps <= a.cfg.max_steps
    with pytest.raises(RuntimeError):
        a.step(0)
    p = probe()
    assert p["ok"] and p["actions"] == list(ACTIONS)


def test_oracle_teacher_solves_every_episode():
    sim = CourierGrid()
    for s in range(50):
        sim.reset(s)
        info = {}
        while not sim.done:
            _, _, _, info = sim.step(oracle_action(sim.state()))
        assert info["reached_goal"], s


def test_uvc_source_respects_another_apps_capture_lock():
    """capture-ownership/1: a card held by GamePilot (another process) is refused."""
    import os
    import subprocess
    import sys
    import textwrap

    from bot_mmorpg.plugins.platform_bridge import capture_lock

    holder = textwrap.dedent("""
        import sys
        from bot_mmorpg.plugins.platform_bridge.capture_lock import CaptureLock
        lock = CaptureLock("uvc-4", app="GamePilot", owner="guide")
        lock.acquire(); print("held", flush=True)
        sys.stdin.readline(); lock.release()
        """)
    p = subprocess.Popen(
        [sys.executable, "-c", holder],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=dict(os.environ),
    )
    opened = []
    try:
        assert p.stdout.readline().strip() == "held"
        assert capture_lock.read_owner("uvc-4")["app"] == "GamePilot"
        src = fs.UVCCaptureSource(4, owner="premium", opener=lambda i: opened.append(i))
        with pytest.raises(fs.DeviceBusyError, match="GamePilot"):
            src.open()
        assert opened == []  # the device was never touched
    finally:
        p.communicate("\n", timeout=10)
    src = fs.UVCCaptureSource(4, owner="premium", opener=lambda i: _FakeCap(i))
    src.open()
    assert capture_lock.read_owner("uvc-4")["app"] == "BOT-MMORPG-AI"
    src.close()
    assert capture_lock.read_owner("uvc-4") is None
