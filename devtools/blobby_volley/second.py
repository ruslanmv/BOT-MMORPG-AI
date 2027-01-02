"""Factory declarations for the new, independently scored challenge."""

from bot_mmorpg.plugins.gameplay.volley_attack import FIELDS as FEATURES
from .app_check import verify_play_v2 as verify_play
from .attacks import FINAL, match, teacher
from .second_engine import checked_engine as engine
from .pilot import (
    ACTIONS as ACTIONS,
    TITLE as TITLE,
    HEADLINE as HEADLINE,
    VIDEO as VIDEO,
)

__all__ = ["FEATURES", "verify_play", "engine", "validate"]
ID = "blobby_volley_v2"
PLAN = "docs/blobby-volley-v2-task.md"
PLAN_SHA256 = "cb7e8ade1a1ee362e392cd9cb0ba3c6413e1840d778fae54199ec4fcb17c4f92"
SOURCES = tuple(
    f"devtools/blobby_volley/{name}"
    for name in (
        "build.py",
        "bridge.cpp",
        "second.py",
        "second_engine.py",
        "matches.py",
        "attacks.py",
        "learn.py",
        "stages.py",
    )
) + tuple(
    f"src/bot_mmorpg/plugins/gameplay/volley_{name}.py"
    for name in ("driver", "attack", "second")
)
COUNTS = dict(final=len(FINAL))


def validate():
    trial = match(
        dict(seed=17, opponent="axji-0-2", player=0, server=0, delay=18), teacher
    )
    if not trial["won"]:
        raise ValueError(f"Teacher failed practice match: {trial}")
    return trial
