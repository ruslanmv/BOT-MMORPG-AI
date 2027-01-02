"""Starting recipes per type of game, learned from our own measured results.

Every recipe comes from models we trained and tested on levels, tracks, maps or
worlds they never saw (the scores on ``docs/games.html``), and from the attempts
that failed. A recipe only *suggests*: it is shown next to a plan, it never changes
the plan, its hash or any gate. Unknown genres get the general recipe.
"""

from __future__ import annotations

from typing import Any

# Lessons that held for every game we tried (most were learned from errors).
GENERAL_TIPS: tuple[str, ...] = (
    "Record several different levels, maps or tracks, and keep one or two aside to "
    "test on. Pictures next to each other in one video look almost the same, so a "
    "test made of them looks better than the AI really is.",
    "Teach things that look the same everywhere (an enemy, another car, a menu, the "
    "horizon). Things that change with every level (the road shape, the ground "
    "colour) were the ones our AI failed on new levels.",
    "Count the pictures of each answer before training. An answer with fewer than "
    "about 40 pictures was always weak; record more of it, or merge it with a "
    "similar answer.",
    "Count unfinished games too. Our volleyball AI won 9 of 48 matches. "
    "Leaving out its 35 timeouts would make it look much better than it was.",
    "Check that both sides can start a game. One volleyball opponent never served "
    "in a practice check, even though the game showed no error.",
    "Compare with guessing. A score only counts if it clearly beats always giving "
    "the most common answer.",
    "Start from zero. Starting from a shared base model made results worse in our "
    "tests so far.",
)

GENRE_RECIPES: dict[str, dict[str, Any]] = {
    "driving": {
        "label": "Racing and driving",
        "effort": "balanced",
        "teach": "Other cars or karts close ahead, which lane you are in, a turn "
        "coming up.",
        "avoid": "Reading the exact road shape to steer: it did not carry over to "
        "new tracks. Try simple speed rules first. If you have checkpoints, teach when to brake too.",
        "record": "At least 8 tracks; keep 2 aside to test.",
        "evidence": [
            "SuperTuxKart kart close ahead: 72% right on 6 new tracks",
            "MetaDrive traffic: 93% right on new maps",
            "highway-env lanes: 300/300 on new drives",
            "Dust Racing 2D with checkpoint data: 4 of 5 new solo laps finished",
        ],
    },
    "flying": {
        "label": "Flying and space",
        "effort": "balanced",
        "teach": "Wings level or banking (the horizon angle), which screen you are "
        "on, where the landing pad is.",
        "avoid": "Teaching a full landing in one go: our lander pilot crashed. Start "
        "with what the AI sees, then add control.",
        "record": "Several airports or star systems, different times of day.",
        "evidence": [
            "FlightGear banking: 92% right at new airports",
            "Endless Sky screens: 104/108 in new star systems",
        ],
    },
    "rpg": {
        "label": "RPG and MMORPG",
        "effort": "quick",
        "teach": "Which screen or menu is open, danger nearby, what is next to "
        "your character.",
        "avoid": "Answers that only appear a few times (rare menus): record each "
        "one on purpose.",
        "record": "Open every menu a few times in two or more play sessions. For pickups, "
        "keep the moments before your character covers the item and after the bag changes.",
        "evidence": [
            "Flare screens: 90/90 on a new play session",
            "NetHack neighbours: 3384/3473 in new dungeons",
        ],
    },
    "survival": {
        "label": "Open world and survival (block worlds)",
        "effort": "balanced",
        "teach": "Find trees and open ground. Let a planner choose a path and "
        "use a rule for each crafting step.",
        "avoid": "Rare ground types: sand and some trees stayed weak in Luanti "
        "because new worlds had almost none. Go and record them on purpose, or "
        "merge them into 'ground'.",
        "record": "Try different worlds. For crafting, keep the picture and wood count "
        "together before each move. Include times when a move fails.",
        "evidence": [
            "Crafter pickaxe with a planner and wood count on 40/40 new worlds",
            "Crafter facing: 3601/3610 in new worlds",
            "Luanti look: 376/713 in new worlds (sky and water good, sand weak)",
        ],
    },
    "shooter": {
        "label": "Shooters",
        "effort": "quick",
        "teach": "Enemy on the left, in the centre or on the right.",
        "avoid": "Mixing very dark and very bright levels without enough of both.",
        "record": "Several maps and game sessions.",
        "evidence": ["ViZDoom enemy position: 1564/1611 in new games"],
    },
    "strategy": {
        "label": "Strategy",
        "effort": "balanced",
        "teach": "Map type or season, danger close to your units.",
        "avoid": "Map types that are rare in your recordings: wasteland in "
        "Widelands stayed weak.",
        "record": "Many different maps, the same number of each type.",
        "evidence": [
            "OpenTTD climate: 164/240 on new maps",
            "Widelands world: 197/364 on new maps (wasteland is hard)",
        ],
    },
    "platformer": {
        "label": "Platformers",
        "effort": "quick",
        "teach": "Which world or theme you are in (ice, forest).",
        "avoid": "Night levels with very few pictures: they stayed weak.",
        "record": "Every world, day and night.",
        "evidence": ["SuperTux world: 130/130 ice and forest on new levels"],
    },
}

GENRE_ALIASES = {
    "racing": "driving",
    "mmorpg": "rpg",
    "open_world": "survival",
    "sandbox": "survival",
    "fps": "shooter",
    "rts": "strategy",
    "space": "flying",
}


def recipe_for(genre: str | None) -> dict[str, Any]:
    """The starting recipe for a genre (or the general one). Never raises."""
    key = str(genre or "").strip().lower().replace("-", "_").replace(" ", "_")
    key = GENRE_ALIASES.get(key, key)
    base = GENRE_RECIPES.get(key)
    out: dict[str, Any] = {
        "genre": key if base else "other",
        "start_from": "zero",
        "general_tips": list(GENERAL_TIPS),
    }
    if base:
        out.update(base)
    else:
        out.update(
            {
                "label": "Other games",
                "effort": "quick",
                "teach": "Something that looks the same in every level.",
                "avoid": "Answers with very few pictures.",
                "record": "Several levels; keep one aside to test.",
                "evidence": [],
            }
        )
    return out


def all_recipes() -> list[dict[str, Any]]:
    return [recipe_for(g) for g in GENRE_RECIPES]
