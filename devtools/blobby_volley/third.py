"""Private return student with a paired practice diagnostic and a new final."""

from bot_mmorpg.plugins.gameplay.volley_return import FIELDS as FEATURES
from bot_mmorpg.plugins.gameplay.volley_third import ASSETS as ASSETS
from .app_check import verify_play_v3 as verify_play
from .pilot import ACTIONS as ACTIONS, TITLE as TITLE, VIDEO as VIDEO
from .returns import FINAL, match, teacher
from .third_engine import OPPONENTS as OPPONENTS, checked_engine as engine

__all__ = ["FEATURES", "verify_play", "engine", "validate"]
ID = "blobby_volley_v3"
HEADLINE = "Can the neural player win more rallies when it receives first?"
PLAN = "docs/blobby-volley-v3-task.md"
PLAN_SHA256 = "fdc21bd9f4699abd0ad0a60eea9893bc066c17e0d7e023c098eb3f56324fe10f"
SOURCES = tuple(
    f"devtools/blobby_volley/{name}"
    for name in (
        "build.py",
        "bridge.cpp",
        "preflight.py",
        "second_engine.py",
        "third_engine.py",
        "pilot.py",
        "third.py",
        "matches.py",
        "returns.py",
        "stages.py",
    )
) + tuple(
    f"src/bot_mmorpg/plugins/gameplay/volley_{name}.py"
    for name in ("driver", "second", "third", "return")
)
COUNTS = dict(final=len(FINAL))


def validate():
    trial = match(
        dict(seed=17, opponent="axji-0-2", player=0, server=0, delay=18), teacher
    )
    if not trial["won"]:
        raise ValueError(f"Teacher failed practice match: {trial}")
    return trial
