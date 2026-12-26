"""Our fighter in whole team matches, and the simple players in the same seat (docs/xonotic-team-fighter-task.md).

  python devtools/xonotic_fighter/play.py practice --eyes eyes.pt --out <folder> --maps catharsis,glowplant --minutes 1.5
  python devtools/xonotic_fighter/play.py final    --eyes eyes.pt --out <folder>        once, with the frozen eyes

The fighter sees the picture only. The game's labels are read for the score, never given to it. Finished matches are kept:
the same command goes on after a stop."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import fight_env as fe  # noqa: E402
import fighter as fr  # noqa: E402
import gentle  # noqa: E402

FINAL_MAPS = ("dance", "implosion", "silentsiege", "vorix")
PLAYERS = ("ai", "spin", "walker")


def match(arena: str, team: str, player: str, eyes, work: Path, minutes: float, seed: int) -> dict:  # fmt: skip
    import numpy as np

    who = {"ai": fr.Fighter(seed).act, "spin": fr.spin, "walker": fr.Walker().act}[player]  # fmt: skip
    last, deaths, was_dead, looked, saw = None, 0, False, 0, 0
    with fe.Match(arena, work, team=team, minutes=minutes + 2) as m:
        me = first = m.labels()[0]
        while me.time - first.time < minutes * 60:
            pic = m.picture()
            small = pic[::6, ::6].astype(np.int16)
            change = 1.0 if last is None else float(np.abs(small - last).mean()) / 32
            last = small
            seen = eyes(pic) if player == "ai" else []
            m.act(**dataclasses.asdict(who(seen, time.time(), change)))
            looked, saw = looked + 1, saw + any(not s.ally for s in seen)
            me = m.labels()[0] or me  # the score, and when the time is over
            deaths, was_dead = deaths + (me.dead and not was_dead), me.dead
    hurt = me.hurt_enemies - first.hurt_enemies, me.hurt_allies - first.hurt_allies
    return {"map": arena, "team": team, "player": player, "kills": me.kills - first.kills, "team_kills": me.team_kills - first.team_kills,
            "hurt_enemies": round(hurt[0]), "hurt_allies": round(hurt[1]), "deaths": deaths, "pictures": looked, "saw_enemy": saw}  # fmt: skip


def verdict(rows: list) -> dict:
    """The written rule: more kills in 14 of 20, twice as many in total, at most 10% of the damage on allies."""
    games = sorted({(r["map"], r["game"]) for r in rows})
    kills = {p: [next(r["kills"] for r in rows if (r["map"], r["game"]) == g and r["player"] == p) for g in games] for p in PLAYERS}  # fmt: skip
    best = max(PLAYERS[1:], key=lambda p: sum(kills[p]))
    ahead = sum(a > b for a, b in zip(kills["ai"], kills[best]))
    ai = [r for r in rows if r["player"] == "ai"]
    enemy, ally = sum(r["hurt_enemies"] for r in ai), sum(r["hurt_allies"] for r in ai)
    share = ally / max(1, enemy + ally)
    return {"matches": len(games), "kills": {p: sum(k) for p, k in kills.items()}, "better_simple_player": best, "ahead_in": ahead,
            "damage_on_allies": round(share, 3), "deaths": sum(r["deaths"] for r in ai),
            "passed": len(games) == 20 and ahead >= 14 and sum(kills["ai"]) >= max(1, 2 * sum(kills[best])) and share <= 0.10}  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("do", choices=("practice", "final"))
    ap.add_argument("--eyes", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--maps", default="catharsis,glowplant")
    ap.add_argument("--games", type=int, default=1, help="matches on each map (practice)")  # fmt: skip
    ap.add_argument("--minutes", type=float, default=1.5)
    ap.add_argument("--players", default="ai,spin,walker")
    a = ap.parse_args()
    from eyes import Eyes

    gentle.begin("Xonotic matches")
    maps, games, minutes, players = a.maps.split(","), a.games, a.minutes, a.players.split(",")  # fmt: skip
    a.out.mkdir(parents=True, exist_ok=True)
    if a.do == "final":
        maps, games, minutes, players = FINAL_MAPS, 5, 3.0, PLAYERS
        used, frozen = hashlib.sha256(a.eyes.read_bytes()).hexdigest(), a.out / "frozen.json"  # fmt: skip
        code = {p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in sorted(HERE.glob("*.py"))}  # fmt: skip
        now = {"eyes": used, "code": code}
        if frozen.exists() and json.loads(frozen.read_text()) != now:
            raise SystemExit("the player changed after the final began: that is not allowed")  # fmt: skip
        frozen.write_text(json.dumps(now, indent=1))
    log = a.out / "matches.jsonl"
    rows = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    done, eyes = {(r["map"], r["game"], r["player"]) for r in rows}, Eyes(a.eyes)
    for g in range(games):
        for arena in maps:
            for player in players:
                if (arena, g, player) in done:
                    continue
                if why := gentle.unsafe(*gentle.power()):
                    raise SystemExit(f"stopped: {why}")
                gentle.rest()
                r = {"game": g, **match(arena, "red" if g % 2 == 0 else "blue", player, eyes, a.out / "match", minutes, g)}  # fmt: skip
                rows.append(r)
                with log.open("a") as f:
                    f.write(json.dumps(r) + "\n")
                print(json.dumps(r), flush=True)
    if set(players) == set(PLAYERS):
        print(json.dumps(verdict(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
