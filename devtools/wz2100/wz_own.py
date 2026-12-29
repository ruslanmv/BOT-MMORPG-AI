"""Warzone 2100: our own AI (devtools/wz2100/botmmo.js) vs the game's NullBot, headless (docs/wz2100-own-ai.md).

Our script is installed as a mod zip in <configdir>/mods/4.4.2/autoload/ (multiplay/skirmish/botmmo.js + .json, and
botidle.js for the 'idle' baseline); the match file goes to <configdir>/tests/. Slots as in wz_match.py: slot 0 is a
third team (NullBot), the two compared AIs take slots 1 and 2. Result rule from wz_match (pre-declared): exactly one
compared AI defeated -> the other wins; else more extracted power wins.

    python3 devtools/wz2100/wz_own.py --maps Sk-Rush,Sk-Mountain --ours botmmo --vs nb_generic --sides both --out r.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim_games"))
from wz_match import AIS, WZ, parse_final  # noqa: E402

OURS = {"botmmo": "botmmo.js", "idle": "botidle.js"}
DEBUG_LOG = None  # set to a path to keep our script's debug lines


def script_sha() -> str:
    return hashlib.sha256((HERE / "botmmo.js").read_bytes()).hexdigest()


def write_mod(cfg: Path) -> None:
    d = cfg / "mods" / "4.4.2" / "autoload"
    d.mkdir(parents=True)
    with zipfile.ZipFile(d / "botmmo.wz", "w") as z:
        z.writestr("multiplay/skirmish/botmmo.js", (HERE / "botmmo.js").read_text())
        z.writestr(
            "multiplay/skirmish/botmmo.json",
            json.dumps(
                {"AI": {"js": "botmmo.js", "name": "BotMMO", "tip": "BOT-MMORPG-AI"}}
            ),
        )
        z.writestr("multiplay/skirmish/botidle.js", (HERE / "idle.js").read_text())
        z.writestr(
            "multiplay/skirmish/botidle.json",
            json.dumps(
                {"AI": {"js": "botidle.js", "name": "BotIdle", "tip": "baseline"}}
            ),
        )


def ai_path(name: str) -> str:
    return f"multiplay/skirmish/{OURS[name]}" if name in OURS else AIS[name]


def match(
    map_name: str,
    slot1: str,
    slot2: str,
    difficulty: str = "Medium",
    timeout: int = 900,
) -> dict:
    ch = {"challenge": {"bases": 3, "difficulty": difficulty, "map": map_name, "maxPlayers": 4, "powerLevel": 1,
                        "scavengers": "false", "version": 2},
          "player_0": {"team": 0, "ai": AIS["nb_generic"]},
          "player_1": {"team": 1, "ai": ai_path(slot1), "difficulty": difficulty},
          "player_2": {"team": 2, "ai": ai_path(slot2), "difficulty": difficulty}}  # fmt: skip
    with tempfile.TemporaryDirectory(prefix="wzown-") as tmp:
        cfg = Path(tmp) / "cfg"
        (cfg / "tests").mkdir(parents=True)
        (cfg / "tests" / "match.json").write_text(json.dumps(ch))
        write_mod(cfg)
        t0 = time.time()
        try:
            p = subprocess.run([WZ, f"--configdir={cfg}", "--skirmish=match.json", "--autogame", "--headless", "--nosound", "--debug=script"],
                               capture_output=True, text=True, errors="replace", timeout=timeout)  # fmt: skip
            log = p.stdout + p.stderr
        except subprocess.TimeoutExpired as e:
            log = (
                (e.stdout or b"").decode(errors="replace")
                if isinstance(e.stdout, bytes)
                else (e.stdout or "")
            )
    fin = parse_final(log)
    if DEBUG_LOG:
        Path(DEBUG_LOG).write_text(
            "\n".join(
                x for x in log.splitlines() if "BOTMMO" in x or "error" in x.lower()
            )
        )
    pl = fin.get("players", {})
    a, b = pl.get(1, {}), pl.get(2, {})
    if a.get("defeated") != b.get("defeated"):
        winner = 2 if a.get("defeated") else 1
    else:
        winner = (
            1
            if a.get("extracted", 0) > b.get("extracted", 0)
            else 2
            if b.get("extracted", 0) > a.get("extracted", 0)
            else 0
        )
    return {"map": map_name, "slot1": slot1, "slot2": slot2, "winner_slot": winner, "game_time_s": fin.get("game_time_s"),
            "players": pl, "wall_s": round(time.time() - t0, 1)}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--maps", required=True)
    ap.add_argument("--ours", default="botmmo", choices=sorted(OURS))
    ap.add_argument("--vs", default="nb_generic")
    ap.add_argument("--sides", default="both", choices=["both", "1", "2"])
    ap.add_argument("--difficulty", default="Medium")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    sides = [1, 2] if a.sides == "both" else [int(a.sides)]
    for m in a.maps.split(","):
        for side in sides:
            s1, s2 = (a.ours, a.vs) if side == 1 else (a.vs, a.ours)
            r = match(m, s1, s2, a.difficulty)
            row = {
                **r,
                "ours": a.ours,
                "ours_slot": side,
                "ours_won": r["winner_slot"] == side,
                "script_sha256": script_sha()[:16],
            }
            print(
                json.dumps(
                    {
                        k: row[k]
                        for k in (
                            "map",
                            "ours",
                            "ours_slot",
                            "ours_won",
                            "winner_slot",
                            "game_time_s",
                            "wall_s",
                        )
                    }
                ),
                flush=True,
            )
            if a.out:
                with open(a.out, "a") as f:
                    f.write(json.dumps(row) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
