"""Which Neverball levels are for practice and which only for the final test. Fixed by a rule, before any practice.

python levels.py   # prints the split
"""

from __future__ import annotations

import hashlib

# The level packs of Neverball 1.6.0 in the order of data/set-*.txt ("misc" is left out: test levels of the makers).
SETS = {
    "easy": "easy peasy coins fence groundbreak goals goslow slightcurve slalom lollipop bumper hole speedbumps roundlaby thwomp2 easyhalfpipe "
    "roundcoins corners greed wakka maze curved mover bumps mazebump",
    "medium": "locks multicurves accordian zigzag roundfloors four hardrise easytele cross sparselines qbert stairs drops telemaze learngrow spiraldn "
    "timer spiralup angle coneskeleton rampdn islands plinko title woodmaze",
    "hard": "grid risers curbs hump pyramid rampup check tilt sync nostairs frogger quads teleport gaps hallways spiralin spread invis ring flip movers "
    "pipe paths poker airways",
    "fwp": "atrium swarm tennis slope oddities tree spacetime museum mountains confetti cargo ramps rails discs ufo adventure rings ladybirds buoys inferno",
    "mym": "descent dance1 drive1 scrambling earthquake glasstower trust loop1 maze1 snow circuit1 comeback maze2 circuit2 ghosts turn assault narrow "
    "loop2 up drive2 running climb hard dance2",
    "mym2": "sonic movinglumps backforth webs speeddance translation movingpath bigball bounces rainbow bombman runstop fall updown basket longpipe "
    "bigcone rodeo littlecones shaker push grinder speed morenarrow freefall",
    "tones": "hurdles easyian canals marble check easyone swoop waves discs bigtube blue swish leaps bumperoo skiball city tonesmaze hotwheels twisted runner",
}


def split() -> tuple[list[str], list[str]]:
    """In every pack the fifth of the levels with the smallest sha256 is the final test; all others are practice."""
    practice, final = [], []
    for pack, names in SETS.items():
        ids = [f"{pack}/{n}" for n in names.split()]
        order = sorted(
            ids,
            key=lambda i: hashlib.sha256(f"neverball-2027:{i}".encode()).hexdigest(),
        )
        hidden = set(order[: len(ids) // 5])
        final += [i for i in ids if i in hidden]
        practice += [i for i in ids if i not in hidden]
    return practice, final


if __name__ == "__main__":
    p, f = split()
    print(len(p), "practice:", *p)
    print(len(f), "final:", *f)
