"""Factory declarations for the private native volleyball pilot."""

from bot_mmorpg.plugins.gameplay.volley_driver import FIELDS, checked_engine

from .app_check import verify_play as verify_play
from .matches import FINAL, match, teacher

FEATURES = FIELDS
engine = checked_engine
ID = "blobby_volley"
TITLE = "Blobby Volley 2"
PLAN = "docs/blobby-volley-task.md"
PLAN_SHA256 = "6296a5c5a8640b97bf938e487060a013241d782a1fd382852deeb25640f31dc6"
SOURCES = tuple(
    f"devtools/blobby_volley/{name}"
    for name in (
        "build.py",
        "bridge.cpp",
        "pilot.py",
        "matches.py",
        "learn.py",
        "stages.py",
    )
) + ("src/bot_mmorpg/plugins/gameplay/volley_driver.py",)
ACTIONS = ("left/wait/right", "jump/ground")
HEADLINE = "Can a neural player win a volleyball match against unfamiliar bots?"
COUNTS = dict(final=len(FINAL))
VIDEO = "Private practice replays only. Install Blobby Volley 2 separately. No public model, desktop release or game count."


def validate():
    trial = match(
        dict(seed=17, opponent="axji-0-2", player=0, server=0, delay=18), teacher
    )
    if not trial["won"]:
        raise ValueError(f"Teacher failed practice match: {trial}")
    return trial
