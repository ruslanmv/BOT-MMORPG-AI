"""Beyond All Reason: unattended offline AI-vs-AI matches on the owner's PC, one JSON line per match.

BAR (Recoil engine, GPL) runs a local skirmish from a start script: two AI teams, we only spectate, nothing goes
online, no account. The headless engine ignores speed settings and skips the UI scripts that could change it, so the
normal engine runs in a small window with our widget (devtools/bar/widgets/botmmo_fast_match.lua, active only in
scripts carrying the mod option botmmo=1): it sets the game speed (--speed, 10x measured: 17.6 game-minutes in 2.3
real minutes), logs the winning ally team at game over and quits. BAR saves every match as a replay (.sdfz), which
can be played back at normal speed with graphics for filming.

    python devtools/bar/bar_match.py --map "Red Comet Remake 1.8" --a BARb --b SimpleAI --seeds 1-4 --out runs.jsonl

Team A starts at the map's first start position, team B at the second; --swap plays every seed twice (sides swapped)
so neither AI keeps the better start. --a-profile / --b-profile pick a BARb profile (config folder) for that side.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path("E:/Beyond-All-Reason/data")
WIDGET = HERE / "widgets" / "botmmo_fast_match.lua"

SCRIPT = """[GAME]
{{
\tMapName={map};
\tGameType={game};
\tIsHost=1;
\tOnlyLocal=1;
\tMyPlayerName=Watcher;
\tHostIP=127.0.0.1;
\tHostPort=0;
\tStartPosType=0;
\tFixedRNGSeed={seed};
\t[PLAYER0]
\t{{
\t\tName=Watcher;
\t\tSpectator=1;
\t\tTeam=0;
\t}}
\t[AI0]
\t{{
\t\tName={name0};
\t\tShortName={ai0};
\t\tTeam=0;
\t\tHost=0;
{opts0}\t}}
\t[AI1]
\t{{
\t\tName={name1};
\t\tShortName={ai1};
\t\tTeam=1;
\t\tHost=0;
{opts1}\t}}
\t[TEAM0]
\t{{
\t\tTeamLeader=0;
\t\tAllyTeam=0;
\t\tSide={side0};
\t}}
\t[TEAM1]
\t{{
\t\tTeamLeader=0;
\t\tAllyTeam=1;
\t\tSide={side1};
\t}}
\t[ALLYTEAM0]
\t{{
\t\tNumAllies=0;
\t}}
\t[ALLYTEAM1]
\t{{
\t\tNumAllies=0;
\t}}
\t[MODOPTIONS]
\t{{
\t\tbotmmo=1;
\t\tbotmmo_speed={speed};
\t}}
}}
"""


def engine_dir(data: Path) -> Path:
    hits = sorted((data / "engine").glob("*/spring.exe"))
    if not hits:
        raise SystemExit(
            f"no BAR engine under {data / 'engine'} (owner: install BAR and start it once)"
        )
    return hits[-1].parent


def game_name(data: Path, tag: str = "byar:test") -> str:
    """The full game name for a rapid tag, from BAR's own downloaded version list."""
    f = (
        data
        / "rapid"
        / "repos-cdn.beyondallreason.dev"
        / tag.split(":")[0]
        / "versions.gz"
    )
    for line in gzip.open(f, "rt", encoding="utf-8", errors="replace"):
        parts = line.strip().split(",")
        if parts and parts[0] == tag:
            return parts[-1]
    raise SystemExit(f"{tag} not in {f}")


def ai_options(profile: str | None) -> str:
    if not profile:
        return ""
    return f"\t\t[Options]\n\t\t{{\n\t\t\tprofile={profile};\n\t\t}}\n"


def write_script(path: Path, *, map_name: str, game: str, seed: int, ai0: str, ai1: str, speed: int,
                 profile0: str | None = None, profile1: str | None = None, side0: str = "Armada",
                 side1: str = "Armada") -> Path:  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SCRIPT.format(map=map_name, game=game, seed=int(seed), ai0=ai0, ai1=ai1, name0=f"A-{ai0}",
                                  name1=f"B-{ai1}", opts0=ai_options(profile0), opts1=ai_options(profile1),
                                  side0=side0, side1=side1, speed=int(speed)), encoding="utf-8")  # fmt: skip
    return path


def parse_result(log: str) -> dict:
    # An AI whose script does not compile does nothing and loses: that is a broken setup, not a result.
    broken = re.findall(
        r"Skirmish AI <[^>]+>: (\S+\.as \(\d+, \d+\) : ERR  : [^\r\n]*)", log
    )
    if broken or "Script: Fix compilation errors!" in log:
        return {
            "over": False,
            "error": "AI script failed to compile",
            "ai_errors": broken[:3],
        }
    m = re.findall(r"BOTMMO gameover frame=(\d+) winners=([\d,]*)", log)
    if not m:
        return {"over": False}
    frame, winners = m[-1]
    return {"over": True, "frame": int(frame), "game_minutes": round(int(frame) / 30 / 60, 2),
            "winners": [int(x) for x in winners.split(",") if x]}  # fmt: skip


def install_widget(data: Path) -> Path:
    dst = data / "LuaUI" / "Widgets" / WIDGET.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(WIDGET, dst)
    return dst


def move_window_of(pid: int, pos, wait_s: float = 60) -> bool:
    """Move the engine window of process pid to pos=(x, y) (Windows only). The engine ignores WindowPosX/Y, so
    a window move is the way to keep it off screen while another game is filmed. Moves a window; sends no input."""
    if os.name != "nt" or not pos:
        return False
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    end = time.time() + wait_s
    while time.time() < end:
        found.clear()
        user32.EnumWindows(proto(cb), 0)
        if found:
            for hwnd in found:  # HWND_BOTTOM, SWP_NOSIZE | SWP_NOACTIVATE
                user32.SetWindowPos(
                    hwnd, 1, int(pos[0]), int(pos[1]), 0, 0, 0x0001 | 0x0010
                )
            return True
        time.sleep(1)
    return False


def slot_env(data: Path, write: Path) -> dict:
    """Environment for a match with its own write folder: maps, games and widgets are still read from BAR's data
    folder (SPRING_DATADIR), while the log, cache and replays go to `write`, so matches no longer share infolog.txt."""
    import os

    env = dict(os.environ)
    sep = ";" if os.name == "nt" else ":"
    env["SPRING_DATADIR"] = sep.join(
        p for p in (str(data), env.get("SPRING_DATADIR", "")) if p
    )
    return env


def play(
    data: Path,
    script: Path,
    timeout_s: float,
    settings: Path,
    window_pos=None,
    write: Path | None = None,
) -> dict:
    eng = engine_dir(data)
    write = (
        Path(write) if write else data
    )  # default: exactly as before (BAR's own folder)
    write.mkdir(parents=True, exist_ok=True)
    log = write / "infolog.txt"
    t0 = time.time()
    demos_before = (
        set((write / "demos").glob("*.sdfz")) if (write / "demos").exists() else set()
    )
    env = slot_env(data, write) if write != data else None
    p = subprocess.Popen([str(eng / "spring.exe"), "--write-dir", str(write), "--config", str(settings), "--window",
                          str(script)], cwd=eng, env=env)  # fmt: skip
    if window_pos:
        move_window_of(p.pid, window_pos)
    try:
        p.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        p.kill()
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    res = parse_result(text)
    new = sorted(
        set((write / "demos").glob("*.sdfz")) - demos_before,
        key=lambda q: q.stat().st_mtime,
    )
    res.update(wall_s=round(time.time() - t0, 1), replay=new[-1].name if new else None)
    if not res["over"] and not res.get("error"):
        res["error"] = (
            "no game over in time"
            if p.returncode is None or time.time() - t0 >= timeout_s
            else "engine exited"
        )
        res["log_tail"] = text.splitlines()[-5:]
    return res


def side_result(winners, swapped: bool, names: list) -> dict:
    """Who won, by TEAM number: names alone cannot tell sides apart in a mirror match (BARb vs BARb)."""
    if not winners:
        return {"winner_team": None, "winner": None, "a_won": None}
    team = winners[0]
    return {
        "winner_team": team,
        "winner": names[team],
        "a_won": team == (1 if swapped else 0),
    }


def parse_seeds(text: str) -> list:
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--map", required=True)
    ap.add_argument(
        "--game", default="", help="full game name (default: BAR's byar:test version)"
    )
    ap.add_argument("--a", default="BARb")
    ap.add_argument("--b", default="SimpleAI")
    ap.add_argument("--a-profile", default=None)
    ap.add_argument("--b-profile", default=None)
    ap.add_argument("--seeds", default="1")
    ap.add_argument(
        "--swap", action="store_true", help="also play each seed with the sides swapped"
    )
    ap.add_argument("--speed", type=int, default=10)
    ap.add_argument("--timeout", type=float, default=900, help="real seconds per match")
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--window-pos",
        default=None,
        help="X,Y of the game window, e.g. -2000,0 to keep it off screen while another game is being filmed",
    )
    ap.add_argument(
        "--slot",
        default=None,
        help="own write folder for this run (e.g. E:/botmmo-results/bar/slots/1): several runs can play at once",
    )
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE.parents[0] / "windows_pc"))
    import gentle

    gentle.on_owner_pc("BAR match", 1, 1)
    data = Path(a.data)
    game = a.game or game_name(data)
    install_widget(data)
    settings = Path(a.out).with_suffix(".springsettings.cfg")
    settings.parent.mkdir(parents=True, exist_ok=True)
    cfg = "XResolutionWindowed = 960\nYResolutionWindowed = 540\nFullscreen = 0\n"
    window_pos = (
        tuple(int(v) for v in a.window_pos.split(",")) if a.window_pos else None
    )
    settings.write_text(cfg, encoding="utf-8")
    out = Path(a.out)
    for seed in parse_seeds(a.seeds):
        for swapped in (False, True) if a.swap else (False,):
            first, second = (
                ((a.b, a.b_profile), (a.a, a.a_profile))
                if swapped
                else ((a.a, a.a_profile), (a.b, a.b_profile))
            )
            script = write_script(out.parent / "scripts" / f"{out.stem}-s{seed}{'-sw' if swapped else ''}.txt",
                                  map_name=a.map, game=game, seed=seed, ai0=first[0], ai1=second[0], speed=a.speed,
                                  profile0=first[1], profile1=second[1])  # fmt: skip
            res = play(data, script, a.timeout, settings, window_pos, write=a.slot)
            names = [
                f"{first[0]}{'/' + first[1] if first[1] else ''}",
                f"{second[0]}{'/' + second[1] if second[1] else ''}",
            ]
            row = {"map": a.map, "game": game, "seed": seed, "team0": names[0], "team1": names[1], "swapped": swapped,
                   **side_result(res.get("winners"), swapped, names), **res}  # fmt: skip
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            print(json.dumps(row), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
