"""Play local, offline Beyond All Reason matches with our Tank Commander, without graphics (dev only).

    python devtools/bar_commander/play.py --home <folder with engine/ and data/> --against BARb:easy --seeds 1-4 \
        --out runs.jsonl [--params params.json] [--parallel 4]

--against: SimpleAI, or BARb:<level> with level easy, medium, hard (the game's own AI). Every match is a new war: the
seed fixes the random numbers, and even seeds swap the start positions. One JSON line per match; a match that breaks
or runs out of time is an error, never a win or a loss. --keep-replays <folder> keeps the replay files for filming.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULTS = {
    "energy": 7.0,  # energy wanted per unit of metal income
    "energy_low": 0.4,  # build energy when the stock falls below this share
    "com_reach": 1100,  # how far the commander goes for a mine
    "com_fear": 250,  # enemy strength that sends the commander home
    "metal_per_factory": 12.0,
    "bank": 350,  # spare metal that starts a new factory
    "com_help": 0,  # until this minute the commander helps the first factory
    "start_energy": 60,
    "start_mines": 3,
    "early_mines": 9,  # until then builders take mines before anything else
    "first_workers": 3,  # builders before the first tank
    "nanos": 1.0,  # build turrets per factory
    "turrets": 0.25,  # small gun towers per mine
    "workers": 3,
    "workers_per_mine": 0.4,
    "tanks_per_worker": 1.5,
    "light": 0.4,
    "main": 0.5,
    "siege": 0.1,
    "rally": 750,
    "wave": 1500,  # army value of the first attack
    "wave_growth": 0.5,
    "wave_max": 9000,
    "retreat": 1.1,  # go home when the enemy nearby is this much stronger
    "guard": 600,  # an armed enemy this close to our buildings gets an answer
    "answer": 2.0,  # how much stronger the answer is
    "answer_range": 2600,
    "repair": 0.35,  # tanks below this health go home for repair
    "com_energy": 110,  # the commander builds energy up to here before anything else
    "air": 0,  # bombers per air strike on the enemy commander (0 = no air force)
    "air_minute": 3.5,  # when the air factory may start
    "air_energy": 150,  # extra energy for it
    "air_patience": 60,  # seconds the bombers wait for the scout before they try the last known place
    "hold": 1500,  # tanks worth this much are enough while the air force is built
    "gunships": 0,  # 1 = the air force uses gunships instead of bombers
    "air_edge": 1,  # 1 = bombers fly round the edge of the map, 0 = straight
    "air_park": 700,  # waiting bombers stand this far behind the base
    "air_blind": 60,  # seconds before they bomb the last known place without seeing the commander
    "air_crew": 0,  # that many builders keep working on the economy before others help the air factory
    "energy_push": 0,  # extra energy wanted while metal piles up and energy is short
    "air_help": 3,  # builders helping it
    "raid_minute": 8,
    "raiders": 0,  # fast scouts that hunt enemy mines
    "base_guns": 2,  # gun towers in front of the base
    "revenge": 1.2,  # after a retreat, wait for this times the enemy strength seen
    "scavenge": 1200,  # how far builders go for wrecks
    "hunt": 600,  # extra wish to attack the enemy commander
    "near": 0.25,
    "debug": 0,
}
FAST = """function widget:GetInfo() return {name="BOTMMO fast", desc="", author="BOT-MMORPG-AI", date="2026",
 license="GPL-2.0", layer=0, enabled=true} end
function widget:GameStart() Spring.SendCommands("setmaxspeed 100") Spring.SendCommands("setminspeed 100") end
function widget:GameFrame(f)
 if f >= %d then Spring.Echo("BOTMMO timeup frame="..f) Spring.SendCommands("quitforce") end
end
function widget:GameOver(w)
 Spring.Echo("BOTMMO gameover frame="..Spring.GetGameFrame().." winners="..table.concat(w or {}, ","))
 Spring.SendCommands("quitforce")
end
"""


def lua_table(values: dict) -> str:
    return "{" + ",".join(f"{k}={float(v)!r}" for k, v in values.items()) + "}"


def start_script(map_name: str, game: str, seed: int, against: str, port: int) -> str:
    ai, _, level = against.partition(":")
    ours = seed % 2  # even seeds: our bot has the first start position
    ours = 0 if ours == 0 else 1
    theirs = 1 - ours
    options = (
        f"\t\t[Options]\n\t\t{{\n\t\t\tprofile={level};\n\t\t}}\n" if level else ""
    )
    team = "\t[TEAM{n}]\n\t{{\n\t\tTeamLeader=0;\n\t\tAllyTeam={n};\n\t\tSide=Armada;\n\t}}\n"
    return (
        f"[GAME]\n{{\n\tMapName={map_name};\n\tGameType={game};\n\tIsHost=1;\n\tMyPlayerName=Commander;\n"
        f"\tHostIP=127.0.0.1;\n\tHostPort={port};\n\tStartPosType=0;\n\tFixedRNGSeed={seed};\n"
        f"\t[PLAYER0]\n\t{{\n\t\tName=Commander;\n\t\tSpectator=0;\n\t\tTeam={ours};\n\t}}\n"
        f"\t[AI0]\n\t{{\n\t\tName=Opponent;\n\t\tShortName={ai};\n\t\tTeam={theirs};\n\t\tHost=0;\n{options}\t}}\n"
        + team.format(n=0)
        + team.format(n=1)
        + "\t[ALLYTEAM0]\n\t{\n\t\tNumAllies=0;\n\t}\n\t[ALLYTEAM1]\n\t{\n\t\tNumAllies=0;\n\t}\n"
        "\t[MODOPTIONS]\n\t{\n\t\tbotmmo_commander=1;\n\t}\n}\n"
    )


def parse(log: str, ours: int) -> dict:
    broken = re.findall(r"Error in \w+\(\):[^\n]*|Failed to load: commander[^\n]*", log)
    if broken:
        return {"error": "our bot broke", "detail": broken[0][:300]}
    if "ERR  :" in log and "Fix compilation errors" in log:
        return {"error": "the opponent did not start"}
    if "BOTMMO commander ready" not in log or "BOTMMO start" not in log:
        return {"error": "our bot did not start"}
    scores = re.findall(r"BOTMMO score dealt=(\d+) taken=(\d+)", log)
    extra = {"dealt": int(scores[-1][0]), "taken": int(scores[-1][1])} if scores else {}
    end = re.findall(r"BOTMMO gameover frame=(\d+) winners=([\d,]*)", log)
    if end:
        frame, winners = end[-1]
        won = [int(x) for x in winners.split(",") if x]
        return {
            "won": won == [ours],
            "draw": len(won) != 1,
            "minutes": round(int(frame) / 1800, 1),
            **extra,
        }
    late = re.findall(r"BOTMMO timeup frame=(\d+)", log)
    if late:
        return {
            "won": False,
            "draw": True,
            "minutes": round(int(late[-1]) / 1800, 1),
            "time_up": True,
            **extra,
        }
    return {"error": "the match did not finish"}


def play(home: Path, against: str, seed: int, params: dict, *, map_name: str, game: str, minutes: float, wall: float,
         port: int, keep: Path | None = None, log_dir: Path | None = None) -> dict:  # fmt: skip
    work = Path(tempfile.mkdtemp(prefix="bar-match-"))
    try:
        for d in ("maps", "packages", "pool", "rapid"):
            (work / d).symlink_to(home / "data" / d)
        widgets = work / "LuaUI" / "Widgets"
        widgets.mkdir(parents=True)
        code = (HERE / "commander.lua").read_text()
        assert "local P = {} --@PARAMS@" in code
        (widgets / "botmmo_commander.lua").write_text(
            code.replace(
                "local P = {} --@PARAMS@",
                "local P = " + lua_table({**DEFAULTS, **params}),
            )
        )
        (widgets / "botmmo_fast.lua").write_text(FAST % int(minutes * 1800))
        script = work / "start.txt"
        script.write_text(start_script(map_name, game, seed, against, port))
        t0 = time.time()
        with open(work / "log.txt", "w") as f:
            try:
                subprocess.run([str(home / "engine/spring-headless"), "--isolation", "--write-dir", str(work), str(script)],
                               stdout=f, stderr=subprocess.STDOUT, timeout=wall, check=False)  # fmt: skip
            except subprocess.TimeoutExpired:
                pass
        log = (work / "log.txt").read_text(errors="replace")
        row = {"against": against, "seed": seed, "map": map_name, "position": 1 + (seed % 2),
               **parse(log, seed % 2), "real_seconds": round(time.time() - t0)}  # fmt: skip
        if log_dir:
            log_dir.mkdir(parents=True, exist_ok=True)
            lines = [
                x
                for x in log.splitlines()
                if "BOTMMO" in x or "Error in" in x or "commander.lua" in x
            ]
            (log_dir / f"{against.replace(':', '-')}-{seed}.log").write_text(
                "\n".join(lines)
            )
        if keep:
            for demo in (work / "demos").glob("*.sdfz"):
                if demo.stat().st_size:
                    keep.mkdir(parents=True, exist_ok=True)
                    dst = keep / f"{against.replace(':', '-')}-seed{seed}.sdfz"
                    shutil.copy2(demo, dst)
                    row["replay"] = dst.name
        return row
    finally:
        shutil.rmtree(work, ignore_errors=True)


def seeds(text: str) -> list[int]:
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--home", type=Path, required=True)
    ap.add_argument("--against", nargs="+", default=["BARb:easy"])
    ap.add_argument("--seeds", type=seeds, default=[1])
    ap.add_argument("--params", type=Path)
    ap.add_argument("--map", default="Red Comet Remake 1.8")
    ap.add_argument("--game", default="Beyond All Reason test-32347-d46b6e9")
    ap.add_argument(
        "--minutes",
        type=float,
        default=40,
        help="game minutes; after that it counts as not won",
    )
    ap.add_argument("--wall", type=float, default=1500)
    ap.add_argument(
        "--parallel", type=int, default=3, help="each match needs about 3 GB of memory"
    )
    ap.add_argument("--port", type=int, default=20000)
    ap.add_argument("--keep-replays", type=Path)
    ap.add_argument("--logs", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    params = json.loads(a.params.read_text()) if a.params else {}
    jobs = [(o, s) for o in a.against for s in a.seeds]
    with ThreadPoolExecutor(a.parallel) as pool:
        futures = [pool.submit(play, a.home.resolve(), o, s, params, map_name=a.map, game=a.game, minutes=a.minutes, wall=a.wall,
                               port=a.port + i, keep=a.keep_replays, log_dir=a.logs) for i, (o, s) in enumerate(jobs)]  # fmt: skip
        for f in futures:
            line = json.dumps(f.result())
            print(line, flush=True)
            if a.out:
                with open(a.out, "a") as h:
                    h.write(line + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
