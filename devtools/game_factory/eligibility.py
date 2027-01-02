"""Read-only preflight for the production queue, before game code or data loads."""

import argparse
import json
from pathlib import Path

from devtools.next_games import held_out, registry
from devtools.next_games.rights import rights_for

QUEUE = (
    "FooBillard++",
    "Trigger Rally",
    "Dust Racing 2D",
    "Blobby Volley 2",
    "X-Moto",
    "CaveExpress",
    "Trophy",
    "Extreme Tux Racer",
    "GL-117",
    "Stunt Rally 3",
)


def inspect(title):
    # Resolve the canonical title before hashing. Never reroll by passing
    # a model ID, dropping punctuation, or substituting a spelling.
    ids = json.loads(
        (Path(held_out.HERE) / "game_ids.json").read_text(encoding="utf-8")
    )
    names = {t.casefold(): t for t in (*ids, *QUEUE)}
    title = names.get(title.strip().casefold())
    if not title:
        raise ValueError("Use an exact Game Scout or production queue title")
    game_id = ids.get(title, registry.slug(title))
    reserved = held_out.held_out(game_id)
    rights = rights_for({"title": title})["category"]
    return dict(
        title=title,
        game_id=game_id,
        held_out=reserved,
        rights=rights,
        can_build=not reserved and rights != "restricted",
        release_approved=False,
    )


def main(argv):
    parser = argparse.ArgumentParser(prog="./factory eligibility", description=__doc__)
    parser.add_argument("title", help="Exact title, e.g. X-Moto")
    args = parser.parse_args(argv)
    try:
        result = inspect(args.title)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0 if result["can_build"] else 1
