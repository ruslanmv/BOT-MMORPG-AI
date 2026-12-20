"""StarCraft II demonstration matches with an event log, for evidence and video production.

Runs the frozen Skyfleet bot (``bots.py`` is not changed: the logger subclass only adds
python-sc2's notification hooks, which Skyfleet does not use) against Blizzard's built-in AI,
saves the native replay and writes one JSON line per game event:

    {"t": 312.4, "kind": "unit_created", "unit": "VoidRay", "army_supply": 18, ...}

Kinds: snapshot (every 10 game-seconds: own army by unit type, workers, bases, enemy units
seen, enemy structures known, army supply, resources), first_contact, own_army_lost,
enemy_structures_down (both from changes between snapshots), result.
These are DEMONSTRATION games on new seeds, kept apart from the frozen final evaluation.

    SC2PATH=/home/user/StarCraftII .dev-data/sims/venv-sc2/bin/python devtools/sc2/demo.py \
        --map ThunderbirdLE --race Zerg --difficulty Hard --seed 9001 --out .dev-data/evidence/starcraft2/demo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def logged_bot(events: list, positions: list | None = None):
    import bots

    class Logged(bots.SkyFleet):
        """Skyfleet plus a snapshot every 10 game-seconds (no decisions change; the game's
        notification hooks are not used: they slowed games down a lot here)."""

        _next = 0.0
        _prev: dict = {}
        _seen = False

        def _counts(self):
            own = {}
            for u in self.units:
                own[u.name] = own.get(u.name, 0) + 1
            return {
                "own_army": {k: v for k, v in own.items() if k != "Probe"},
                "workers": own.get("Probe", 0),
                "own_structures": self.structures.amount,
                "bases": self.townhalls.amount,
                "enemy_units_seen": self.enemy_units.filter(
                    lambda e: not e.is_snapshot
                ).amount,
                "enemy_structures_known": self.enemy_structures.amount,
                "army_supply": int(self.supply_army),
                "minerals": self.minerals,
                "vespene": self.vespene,
            }

        _next_pos = 0.0

        def _positions(self):
            """Map layout once, then every unit and building twice per game-second (ours and
            every enemy currently visible), for a top-down map view drawn from game data."""
            if positions is None:
                return
            if not positions:
                gi = self.game_info
                grid = gi.pathing_grid.data_numpy
                height = gi.terrain_height.data_numpy
                pa = gi.playable_area
                positions.append({
                    "kind": "map", "map_size": [gi.map_size.width, gi.map_size.height],
                    "playable": [pa.x, pa.y, pa.width, pa.height],
                    "pathing": grid.astype(int).tolist(), "height": height.astype(int).tolist(),
                    "our_start": [self.start_location.x, self.start_location.y],
                    "enemy_starts": [[p.x, p.y] for p in self.enemy_start_locations],
                    "minerals": [[m.position.x, m.position.y] for m in self.mineral_field],
                })  # fmt: skip
            if self.time < self._next_pos:
                return
            self._next_pos = self.time + 0.5

            def rows(group, structure):
                return [[u.name, round(u.position.x, 1), round(u.position.y, 1),
                         round(u.health_percentage, 2), 1 if structure else 0, 1 if u.is_flying else 0,
                         u.tag % 1000003, round(u.radius, 2)]
                        for u in group]  # fmt: skip

            positions.append({
                "t": round(self.time, 2),
                "own": rows(self.units, False) + rows(self.structures, True),
                "enemy": rows(self.enemy_units.filter(lambda e: not e.is_snapshot), False)
                + rows(self.enemy_structures, True),
            })  # fmt: skip

        async def on_step(self, iteration):
            await super().on_step(iteration)
            self._positions()
            if self.time < self._next:
                return
            self._next = self.time + 10.0
            now = self._counts()
            ev = {"t": round(self.time, 1), "kind": "snapshot", **now}
            if not self._seen and now["enemy_units_seen"]:
                self._seen = True
                events.append(
                    {
                        "t": ev["t"],
                        "kind": "first_contact",
                        "enemy_units_seen": now["enemy_units_seen"],
                    }
                )
            p = self._prev
            if p:
                lost = sum(
                    max(0, p["own_army"].get(k, 0) - now["own_army"].get(k, 0))
                    for k in p["own_army"]
                )
                if lost:
                    events.append(
                        {"t": ev["t"], "kind": "own_army_lost", "count": lost}
                    )
                gone = p["enemy_structures_known"] - now["enemy_structures_known"]
                if gone > 0:
                    events.append(
                        {"t": ev["t"], "kind": "enemy_structures_down", "count": gone}
                    )
            events.append(ev)
            self._prev = now

    return Logged()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--map", required=True)
    ap.add_argument("--race", default="Zerg", choices=["Terran", "Zerg", "Protoss"])
    ap.add_argument("--difficulty", default="Hard")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--limit", type=int, default=1800)
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--positions", action="store_true", help="also log unit positions (map view)"
    )
    o = ap.parse_args(argv)

    from sc2 import maps
    from sc2.data import Difficulty, Race
    from sc2.main import run_game
    from sc2.player import Bot, Computer

    out = Path(o.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    name = f"skyfleet-{o.map}-{o.race.lower()}-{o.difficulty.lower()}-s{o.seed}"
    events: list = []
    positions: list | None = [] if o.positions else None
    bot = logged_bot(events, positions)
    result = run_game(
        maps.get(o.map),
        [
            Bot(Race.Protoss, bot),
            Computer(getattr(Race, o.race), getattr(Difficulty, o.difficulty)),
        ],
        realtime=False,
        game_time_limit=o.limit,
        random_seed=o.seed,
        save_replay_as=str(out / f"{name}.SC2Replay"),
    )
    events.append(
        {
            "t": round(bot.time, 1),
            "kind": "result",
            "result": str(result).split(".")[-1],
        }
    )
    (out / f"{name}.events.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in events)
    )
    if positions is not None:
        import gzip

        with gzip.open(out / f"{name}.positions.jsonl.gz", "wt") as f:
            f.write("".join(json.dumps(p) + "\n" for p in positions))
    bots_sha = hashlib.sha256((HERE / "bots.py").read_bytes()).hexdigest()
    meta = {
        "schema": "sc2-demo-match.v1",
        "label": "demonstration (not the frozen final evaluation)",
        "map": o.map, "enemy_race": o.race, "difficulty": o.difficulty, "seed": o.seed,
        "result": str(result).split(".")[-1], "game_seconds": round(bot.time, 1),
        "bot": "devtools/sc2/bots.py", "bot_sha256": bots_sha,
        "replay": f"{name}.SC2Replay", "events": f"{name}.events.jsonl",
        "positions": f"{name}.positions.jsonl.gz" if positions is not None else None,
        "game_version": "StarCraft II 4.10 (Linux AI package)",
    }  # fmt: skip
    (out / f"{name}.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
