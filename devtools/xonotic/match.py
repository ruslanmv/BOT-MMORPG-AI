"""Run one Xonotic deathmatch (2 MMO-* bots vs 2 STOCK-* bots) on a local dedicated server and
score it from the event log. Dev only, no humans, nothing online. See docs/xonotic-task.md.

  python3 devtools/xonotic/match.py --map stormkeep --progs WORK/progs.dat --out results.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

XON = Path(os.environ.get("XON", "/home/user/Xonotic"))
# name, model, skin, shirt, pants, team, then 12 skill offsets: all 0 so both sides are equal.
BOTS = os.environ.get("XON_BOTS", "MMO-A,STOCK-A,MMO-B,STOCK-B").split(",")
JOIN = re.compile(r"^:join:(\d+):\d+:bot:(.*)$")
KILL = re.compile(r"^:kill:(frag|suicide|accident|tk):(\d+):(\d+)")


def bots_file(path: Path) -> None:
    rows = ["\t".join([n, "gak", "0", "4", "0", "0"] + ["0"] * 12) for n in BOTS]
    path.write_text("\n".join(rows) + "\n")


def score(log: str, ours: str = "MMO-", theirs: str = "STOCK-") -> dict:
    names: dict[str, str] = {}
    side = {"ours": {"frags": 0, "suicides": 0}, "stock": {"frags": 0, "suicides": 0}}
    per_bot: dict[str, int] = {}
    over = False
    for line in log.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", line)
        m = JOIN.match(line)
        if m:
            names[m.group(1)] = m.group(2).replace("[BOT]", "")
            continue
        if line.startswith(":gameover"):
            over = True
            break
        m = KILL.match(line)
        if not m:
            continue
        kind, killer, victim = m.group(1), m.group(2), m.group(3)
        if kind == "frag":
            who = names.get(killer, "")
            per_bot[who] = per_bot.get(who, 0) + 1
            s = (
                "ours"
                if who.startswith(ours)
                else "stock"
                if who.startswith(theirs)
                else None
            )
            if s:
                side[s]["frags"] += 1
        else:  # suicide / accident / team kill: count against the victim's side
            who = names.get(victim, names.get(killer, ""))
            s = (
                "ours"
                if who.startswith(ours)
                else "stock"
                if who.startswith(theirs)
                else None
            )
            if s:
                side[s]["suicides"] += 1
    o = side["ours"]["frags"] - side["ours"]["suicides"]
    t = side["stock"]["frags"] - side["stock"]["suicides"]
    return {
        "names": sorted(names.values()),
        "ours": side["ours"],
        "stock": side["stock"],
        "score_ours": o,
        "score_stock": t,
        "ours_won": o > t,
        "complete": over,
        "per_bot": per_bot,
        "join_order": list(names.values()),
    }


def play(
    map_name: str,
    progs: Path | None,
    minutes: int = 5,
    skill: int = 6,
    slowmo: int = 20,
    ours: str = "MMO-",
) -> dict:
    theirs = "STOCK-" if ours == "MMO-" else "MMO-"
    with tempfile.TemporaryDirectory(prefix="xon-") as tmp:
        home = Path(tmp)
        (home / "data").mkdir()
        bots_file(home / "data" / "botmmo-bots.txt")
        if progs:
            (home / "data" / "progs.dat").write_bytes(Path(progs).read_bytes())
        cmd = [
            str(XON / "xonotic-linux64-dedicated"),
            "-userdir",
            str(home),
            "+set",
            "sv_eventlog",
            "1",
            "+set",
            "sv_eventlog_console",
            "1",
            "+set",
            "bot_config_file",
            "botmmo-bots.txt",
            "+set",
            "bot_join_empty",
            "1",
            "+set",
            "bot_number",
            "4",
            "+set",
            "skill",
            str(skill),
            "+set",
            "g_warmup",
            "0",
            "+set",
            "timelimit_override",
            str(minutes),
            "+set",
            "fraglimit_override",
            "0",
            "+set",
            "g_maplist",
            map_name,
            "+set",
            "g_maplist_shuffle",
            "0",
            "+set",
            "slowmo",
            str(slowmo),
            "+set",
            "g_botmmo_prefix",
            ours,
            "+map",
            map_name,
        ]
        t0 = time.time()
        log = home / "server.log"
        with open(log, "w") as lf:
            # must run from the game folder, or the server can't find its maps
            p = subprocess.Popen(
                cmd,
                cwd=str(XON),
                stdin=subprocess.PIPE,
                stdout=lf,
                stderr=subprocess.STDOUT,
                text=True,
            )
            deadline = t0 + minutes * 60 / slowmo * 3 + 60
            while (
                time.time() < deadline and p.poll() is None
            ):  # stop at the first gameover
                time.sleep(1)
                if ":gameover" in log.read_text(errors="replace"):
                    break
            try:
                p.stdin.write("quit\n")
                p.stdin.flush()
            except OSError:
                pass
            try:
                p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        out = [log.read_text(errors="replace")]
        res = score("".join(out), ours, theirs)
        res["ours_prefix"] = ours
        res.update(
            {
                "map": map_name,
                "minutes": minutes,
                "skill": skill,
                "seconds": round(time.time() - t0, 1),
            }
        )
        return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", required=True)
    ap.add_argument(
        "--progs", help="our compiled progs.dat (omit = stock game code on both sides)"
    )
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--label", default="")
    ap.add_argument("--out")
    a = ap.parse_args()
    global BOTS
    base = list(BOTS)
    for i in range(a.repeats):
        # alternate the bot-list order every match so neither side always comes first in the file
        BOTS = base if i % 2 == 0 else base[1:] + base[:1]
        # and alternate which name group gets our code (every 2 matches), so any name or
        # list-position effect hits both sides equally
        ours = "MMO-" if (i // 2) % 2 == 0 else "STOCK-"
        r = play(a.map, Path(a.progs) if a.progs else None, ours=ours)
        r["list_order"] = BOTS
        r["label"] = a.label
        print(json.dumps(r), flush=True)
        if a.out:
            with open(a.out, "a") as f:
                f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
