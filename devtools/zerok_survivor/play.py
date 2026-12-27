"""Play Zero-K survival matches without graphics (dev only). See docs/zerok-survivor-task.md.

python -I play.py --engine DIR --data DIR --level Normal --seed 1 [--bot ours|CAI] [--numbers FILE] [--minutes 60] --out DIR
"""

import argparse
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME, MAP = "Zero-K v1.14.12.6", "TitanDuel 2.2"
WATCH = """function widget:GetInfo() return {name="BOTMMO watch", desc="", author="", date="", license="GPL", layer=0, enabled=true} end
function widget:Update() if Spring.GetGameFrame() < 1 and math.random() < 0.05 then Spring.SendCommands("forcestart") end end
function widget:GameStart() Spring.SendCommands("setmaxspeed 100") Spring.SendCommands("setminspeed 100") end
function widget:GameFrame(f)
 if f % 1800 == 0 then Spring.Echo("BOTMMO minute=" .. f / 1800 .. " units=" .. Spring.GetTeamUnitCount(0)) end
 if f == @END@ then Spring.Echo("BOTMMO timeup") Spring.SendCommands("quitforce") end
end
function widget:GameOver(w) Spring.Echo("BOTMMO gameover frame=" .. Spring.GetGameFrame() .. " winners=" .. table.concat(w or {}, ","))
 Spring.SendCommands("quitforce") end
"""


def lua(v):
    return "{ " + ", ".join(f"{k} = {x}" for k, x in v.items()) + " }"


def play(engine, data, level, seed, bot, numbers, minutes, out, wall=900):
    out.mkdir(parents=True, exist_ok=True)
    name = f"{bot}-{level.replace(' ', '')}-seed{seed}"
    work = Path(tempfile.mkdtemp(prefix="zk-"))
    try:
        for d in ("maps", "packages", "pool", "rapid"):
            (work / d).symlink_to(data / d)
        (work / "LuaUI/Widgets").mkdir(parents=True)
        (work / "LuaUI/Config").mkdir(parents=True)
        (work / "LuaUI/Config/ZK_data.lua").write_text(
            'return {["Local Widgets Config"] = {useLocalWidgets = true, useLocalWidgetsFirst = true}, version = 8}\n'
        )
        ours = bot == "ours"
        if ours:
            src = (HERE / "survivor.lua").read_text()
            base = dict(
                re.findall(
                    r"(\w+) = ([\d.]+)",
                    src[src.index("local P = {") : src.index("--@NUMBERS@")],
                )
            )
            base |= {**(numbers or {}), "minutes": minutes}
            a, b = src.index("local P = {"), src.index("--@NUMBERS@")
            src = src[:a] + "local P = " + lua(base) + src[b:]
        else:
            src = WATCH.replace("@END@", str(int(minutes * 1800)))
        (work / "LuaUI/Widgets/botmmo.lua").write_text(src)
        player = "Team=0;" if ours else "Spectator=1;"
        ai = "" if ours else f"[AI1] {{ Name=Ours; ShortName={bot}; Team=0; Host=0; }}"
        (
            work / "start.txt"
        ).write_text(f"""[GAME] {{ MapName={MAP}; GameType={GAME}; IsHost=1; MyPlayerName=Player; HostIP=127.0.0.1;
HostPort={random.randint(26000, 45000)}; StartPosType=0; FixedRNGSeed={seed};
[PLAYER0] {{ Name=Player; {player} }} {ai} [AI0] {{ Name=Waves; ShortName=Chicken: {level}; Team=1; Host=0; }}
[TEAM0] {{ TeamLeader=0; AllyTeam=0; }} [TEAM1] {{ TeamLeader=0; AllyTeam=1; }} [ALLYTEAM0] {{ NumAllies=0; }} [ALLYTEAM1] {{ NumAllies=0; }} }}
""")
        t = time.time()
        with open(out / f"{name}.log", "w") as f:
            try:
                subprocess.run(
                    [
                        str(engine / "spring-headless"),
                        "--isolation",
                        "--write-dir",
                        str(work),
                        str(work / "start.txt"),
                    ],
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    timeout=wall,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                pass
        for d in (work / "demos").glob("*.sdfz"):
            shutil.copy2(d, out / f"{name}.sdfz")
    finally:
        shutil.rmtree(work)
    log = (out / f"{name}.log").read_text(errors="replace")
    over = re.search(r"BOTMMO gameover frame=(\d+) winners=([\d,]*)", log)
    won = bool(over) and over[2] == "0"
    lasted = (
        int(over[1]) / 1800 if over else (minutes if "BOTMMO timeup" in log else None)
    )  # None: a broken match
    kill = re.search(r"gameover.*killed=(\d+)", log)
    return {
        "bot": bot,
        "level": level,
        "seed": seed,
        "minutes": lasted and round(lasted, 2),
        "won": won,
        "alive_at_end": lasted is not None and (won or not over),
        "killed": kill and int(kill[1]),
        "real_seconds": round(time.time() - t),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--engine", type=Path, required=True)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--level", default="Normal")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--bot", default="ours", choices=("ours", "CAI"))
    p.add_argument("--numbers", type=Path)
    p.add_argument("--minutes", type=float, default=60)
    a = p.parse_args()
    row = play(
        a.engine.resolve(),
        a.data.resolve(),
        a.level,
        a.seed,
        a.bot,
        a.numbers and json.loads(a.numbers.read_text()),
        a.minutes,
        a.out,
    )
    with open(a.out / "matches.jsonl", "a") as f:
        f.write(json.dumps(row) + "\n")
    print(json.dumps(row))


if __name__ == "__main__":
    sys.exit(main())
