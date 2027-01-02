"""Game-specific declarations for the shared private model factory."""

from bot_mmorpg.plugins.gameplay.dust_driver import PRACTICE, engine_path
from .app_check import verify_play as verify_play
from .laps import DEVELOPMENT, SEALED, lap, teacher

ID = "dust_racing"
TITLE = "Dust Racing 2D"
PLAN = "docs/dust-racing-2d.md"
PLAN_SHA256 = "26e663341a28eb0a3b0e0a974079d7a023e4db58ab71cdd664f2d43f017ce191"
SOURCES = tuple(
    f"devtools/dust_racing/{name}"
    for name in (
        "build.py",
        "instrument.py",
        "control.inc",
        "pilot.py",
        "laps.py",
        "learn.py",
        "stages.py",
    )
) + ("src/bot_mmorpg/plugins/gameplay/dust_driver.py",)
ACTIONS = ("steer right/straight/left", "brake/coast/accelerate")
FEATURES = (
    "heading error",
    "absolute error",
    "speed",
    "yaw change",
    "distance",
    "bend",
    "absolute bend",
)
HEADLINE = "Can a neural driver finish a lap on five unseen circuits?"
COUNTS = dict(final=len(SEALED))
VIDEO = "Solo time trial. Use practice footage only. Game installed separately. No public model, opponent or desktop release."
engine = engine_path


def validate():
    tracks = sorted(
        p.stem for p in (engine().parent / "engine/data/levels").glob("*.trk")
    )
    if tracks != sorted(PRACTICE + DEVELOPMENT + SEALED) or len(set(tracks)) != 16:
        raise ValueError("Expected 16 distinct stock tracks")
    result = lap(PRACTICE[0], teacher)
    if result["lap"] != 1:
        raise ValueError(f"Teacher failed practice: {result}")
    return result
