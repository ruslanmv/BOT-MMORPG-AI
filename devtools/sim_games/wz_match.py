"""Warzone 2100: run headless AI-vs-AI skirmish matches and read who won (development only).

Warzone 2100 (GPL-2.0+, https://wz2100.net/) comes from apt (``warzone2100``) and is never
redistributed. ``--skirmish=<file> --autogame --headless`` plays a whole game with the game's own
AI scripts and no window (about 20 game minutes in ~20 s here). The final "Game State" table marks
each defeated player with ``x``. Debian's launcher wraps the game in bubblewrap and needs
``/dev/dri``; we call ``warzone2100.real`` directly instead.

    python3 devtools/sim_games/wz_match.py --map Sk-HighGround --p0 semperfi --p1 nb_generic --repeats 2
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

WZ = "/usr/games/warzone2100.real"
AIS = {
    "semperfi": "multiplay/skirmish/semperfi.js",
    "nb_generic": "multiplay/skirmish/nb_generic.js",
    "cobra": "multiplay/skirmish/Cobra.js",
    "bonecrusher": "multiplay/skirmish/bonecrusher.js",
    "nexus": "multiplay/skirmish/nexus.js",
}
ROW = re.compile(
    r"^\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\(\d+/\d+\)\s*\|\s*(\d+)\s*\|\s*(-?\d+)\s*\|\s*(x?)\s*$"
)


def challenge(map_name: str, p0: str, p1: str, players: int, difficulty: str) -> dict:
    """Slot 0 is the local player's slot and plays handicapped in --autogame (measured: it lost
    every NullBot-vs-NullBot game), so the two compared AIs take slots 1 and 2 and slot 0 is a
    third, separate team (NullBot) that both of them face alike."""
    return {
        "challenge": {
            "bases": 3,
            "difficulty": difficulty,
            "map": map_name,
            "maxPlayers": players,
            "powerLevel": 1,
            "scavengers": "false",
            "version": 2,
        },
        "player_0": {"team": 0, "ai": AIS["nb_generic"]},
        "player_1": {"team": 1, "ai": AIS[p0], "difficulty": difficulty},
        "player_2": {"team": 2, "ai": AIS[p1], "difficulty": difficulty},
    }


def parse_final(log: str) -> dict:
    """Last Game State table: per player (extracted power, kills, structures, units, defeated)."""
    blocks = log.split("Game State [")
    if len(blocks) < 2:
        return {}
    last = blocks[-1]
    t = re.search(r"gameTime: (\d+)", last)
    rows = {}
    for line in last.splitlines():
        m = ROW.match(line)
        if m:
            rows[int(m.group(1))] = {
                "name": m.group(2),
                "extracted": int(m.group(3)),
                "kills": int(m.group(4)),
                "structures": int(m.group(5)),
                "units": int(m.group(6)),
                "defeated": m.group(8) == "x",
            }
    return {"game_time_s": int(t.group(1)) / 1000 if t else None, "players": rows}


def decide(a: dict, b: dict):
    """Pre-declared result (docs/wz2100-strategy-picker.md): 0 = first compared AI, 1 = second.
    If exactly one is defeated, the other wins; else more extracted power wins; else None."""
    if not a or not b:
        return None
    if a["defeated"] != b["defeated"]:
        return 1 if a["defeated"] else 0
    if a["extracted"] != b["extracted"]:
        return 0 if a["extracted"] > b["extracted"] else 1
    return None


def run_match(
    map_name: str,
    p0: str,
    p1: str,
    players: int = 3,
    difficulty: str = "Medium",
    wall_timeout: int = 600,
) -> dict:
    with tempfile.TemporaryDirectory(prefix="wz-") as tmp:
        cfg = Path(tmp) / "cfg"
        (cfg / "tests").mkdir(parents=True)
        (cfg / "tests" / "match.json").write_text(
            json.dumps(challenge(map_name, p0, p1, players, difficulty))
        )
        t0 = time.time()
        try:
            proc = subprocess.run(
                [
                    WZ,
                    f"--configdir={cfg}",
                    "--skirmish=match.json",
                    "--autogame",
                    "--headless",
                    "--nosound",
                ],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=wall_timeout,
            )
            log, timed_out = proc.stdout + proc.stderr, False
        except subprocess.TimeoutExpired as e:
            log, timed_out = (
                (e.stdout or b"").decode(errors="replace")
                if isinstance(e.stdout, bytes)
                else (e.stdout or ""),
                True,
            )
    res = parse_final(log)
    pl = res.get("players", {})
    winner = decide(pl.get(1, {}), pl.get(2, {}))
    return {
        "map": map_name,
        "p0": p0,
        "p1": p1,
        "winner": winner,
        "game_time_s": res.get("game_time_s"),
        "wall_s": round(time.time() - t0, 1),
        "timed_out": timed_out,
        "players": pl,
        "error": None if pl else "no final table",
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--map", required=True)
    p.add_argument("--p0", required=True, choices=sorted(AIS))
    p.add_argument("--p1", required=True, choices=sorted(AIS))
    p.add_argument("--players", type=int, default=3)
    p.add_argument("--repeats", type=int, default=1)
    a = p.parse_args()
    for _ in range(a.repeats):
        print(json.dumps(run_match(a.map, a.p0, a.p1, a.players)), flush=True)


if __name__ == "__main__":
    main()
