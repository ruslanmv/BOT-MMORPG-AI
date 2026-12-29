"""Four ways to play for the same explorer (the owner's design, 2026-12-28). A mode only sets options; it never switches fighting
on (that is --fight and its checks) and never touches the limits that keep her alive (KEEP).

exploration  see new places first; follows paths and chest markers; picks up what lies on the way; fights one weak enemy at a time
farming      first a round over known ground to things she met before (farm_round.py; --farm "Cor Lapis" names what to collect), then
             as exploration. With fewer than 3 known things in reach it explores.
berserker    does not walk around enemies, fights them from 5 levels below the fighter (else 10), rests half as long. Still one at a time:
             only the biggest bar's level is read, a second enemy would be unknown. Going to look for enemies is not built yet.
             NOT tried in the game.
levelup      the owner's wish (2026-12-28): gain levels by fighting many weak enemies. The explorer part is berserker's (does not walk
             around enemies, fights from 5 levels below the fighter); between runs the loop (night/levelup_loop.py) goes LOOKING for enemies with
             the small-enemy hunter and the fighter's combo. Still one at a time and the same limits that keep her alive.
             Chests first: it follows chest markers and opens chests with F (the owner, 2026-12-28), as long as the chest check has passed.
"""

from __future__ import annotations

KEEP = ("most_enemies", "start_health", "fight_allowed", "eyes_passed", "leave_health", "stop_health", "fast_loss", "fight_s", "first_guess", "run_when_hit", "sure", "looks")  # fmt: skip
MODES = {
    "exploration": {"items": True, "paths": True, "chest_marker": True, "limits": {}, "weaker_by": 10},
    "farming": {"items": True, "farm": "", "paths": True, "chest_marker": True, "limits": {}, "weaker_by": 10},
    "berserker": {
        "items": True,
        "paths": True,
        "chest_marker": True,
        "room": 0,
        "limits": {"rest_s": 30.0},
        "weaker_by": 5,
    },
    "levelup": {
        "items": True,
        "chests": True,  # the owner: chests are always a priority while levelling (opened only while prompts.py's chest check has passed)
        "paths": True,
        "chest_marker": True,
        "room": 0,
        "limits": {"rest_s": 30.0},
        "weaker_by": 5,
    },
}


def apply(a, name=None) -> dict:
    """Sets the options of mode ``name`` on the parsed arguments and returns what the fight judge needs. Without a name nothing changes."""
    if not name:
        return {}
    mode = MODES[name]
    for key, value in mode.items():
        if key == "farm" and getattr(a, "farm", None):
            continue  # the wishes the user typed
        if key not in ("limits", "weaker_by"):
            setattr(a, key, value)
    return {"limits": dict(mode["limits"]), "weaker_by": mode["weaker_by"]}
