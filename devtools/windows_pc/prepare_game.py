"""Get Rocket League, Dota 2 and Beyond All Reason ready on the owner's PC up to the owner's own install + login.

Installs no game and logs in nowhere (handoff section 11.3). It finds a game where its official installer puts it,
says what is ready and what the owner still has to do, and prepares our side:

    python devtools/windows_pc/prepare_game.py status rocket_league|dota2|beyond_all_reason|all
    python devtools/windows_pc/prepare_game.py dota2-install-bots      # copy devtools/dota2/bots into Dota 2 (backup first)
    python devtools/windows_pc/prepare_game.py bar-script --out E:/botmmo-data/bar/ai_vs_ai.txt [--map ...]

Matches are local and offline only (vs the game's own bots); recording: devtools/windows_pc/game_record.py.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import sys
from pathlib import Path, PureWindowsPath

REPO = Path(__file__).resolve().parents[2]
LOCAL = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
PROGRAMDATA = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData"))
# Owner (2026-12-23): new games are installed on E: (C: is small). The installers' own records are read first.
GAMES = Path(os.environ.get("BOTMMO_GAMES_DRIVE", "E:/"))


# Owner, 2026-12-24: an external drive (H:) also holds games (Dota 2 in H:\SteamLibrary); C: stays free.
GAME_DRIVES = {
    d.strip().upper()
    for d in os.environ.get("BOTMMO_GAME_DRIVES", "E:,H:").split(",")
    if d.strip()
}


def on_games_drive(path) -> bool:
    # Windows drive letters, read the same way on any OS (the command center checks this on Linux)
    if not path:
        return False
    drive = PureWindowsPath(str(path)).drive.upper()
    return drive == PureWindowsPath(str(GAMES)).drive.upper() or drive in GAME_DRIVES


def with_drive_note(status: dict, installed) -> dict:
    """Flag a game that was installed somewhere other than the games drive (the owner wants E:)."""
    if installed and not on_games_drive(installed):
        status["note"] = (
            f"installed on {PureWindowsPath(str(installed)).drive}, not on {PureWindowsPath(str(GAMES)).drive} as the owner wants"
        )
    return status


# ---------- Rocket League (Epic) + RLBot v5 ----------
def epic_install(display_name: str) -> Path | None:
    """Install folder of an Epic Games Store game, from the launcher's own manifests."""
    for item in glob.glob(
        str(
            PROGRAMDATA / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests" / "*.item"
        )
    ):
        try:
            data = json.loads(Path(item).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("DisplayName", "").lower() == display_name.lower() and data.get(
            "InstallLocation"
        ):
            return Path(data["InstallLocation"])
    return None


def rocket_league_folders() -> list:
    """Where Epic puts Rocket League on every games drive (owner, 2026-12-24: it is on H:\\Epic Games)."""
    roots = [GAMES] + [Path(d + "/") for d in sorted(GAME_DRIVES)]
    return [
        r / "Epic Games" / n for r in roots for n in ("rocketleague", "RocketLeague")
    ]


def status_rocket_league() -> dict:
    game = epic_install("Rocket League") or next(
        (p for p in rocket_league_folders() if p.exists()), None
    )
    server = LOCAL / "RLBot5" / "bin" / "RLBotServer.exe"
    venv = REPO / ".dev-data" / "sims" / "venv-rlbot" / "Scripts" / "python.exe"
    ready = {
        "rocket_league_installed": str(game) if game else None,
        "rlbot_v5_server": str(server) if server.exists() else None,
        "our_python_env": str(venv) if venv.exists() else None,
        "match": "devtools/rlbot/v5/match_1v1_vs_pro.toml (1v1, DFH Stadium, vs Psyonix Pro, offline, replays saved)",
        "bot": "devtools/rlbot/v5/bot.py + striker_logic.py (dry-run tested)",
    }
    steps = []
    if not game:
        steps += ["Install the Epic Games Launcher (epicgames.com) and sign in with your Epic account.",
                  f"Get Rocket League (free) and install it on E: or H: (Epic asks for the folder: {GAMES / 'Epic Games'}); "
                  "start it once, then close it."]  # fmt: skip
    if not server.exists():
        steps.append(
            "Install RLBot v5 from rlbot.org (official, free). Check its rules page: offline bot matches only."
        )
    steps.append(
        "Tell Claude 'Rocket League ready': it runs devtools/rlbot/v5/run_match.py and records the match."
    )
    return with_drive_note(
        {"game": "rocket_league", "ready": ready, "owner_steps": steps}, game
    )


# ---------- Dota 2 (Steam) ----------
def steam_libraries() -> list:
    roots = []
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            roots.append(Path(winreg.QueryValueEx(k, "SteamPath")[0]))
    except (ImportError, OSError):
        pass
    roots += [
        Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam",
        GAMES / "SteamLibrary",
        GAMES / "Steam",
    ]
    libs = []
    for root in roots:
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if vdf.exists():
            for line in vdf.read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = line.strip().split('"')
                if len(parts) >= 4 and parts[1] == "path":
                    libs.append(Path(parts[3].replace("\\\\", "\\")))
        libs.append(root)
    out = []
    for lib in libs:
        if lib not in out:
            out.append(lib)
    return out


def dota_folder() -> Path | None:
    for lib in steam_libraries():
        p = lib / "steamapps" / "common" / "dota 2 beta"
        if (p / "game" / "dota").exists():
            return p
    return None


def status_dota2() -> dict:
    game = dota_folder()
    bots_src = REPO / "devtools" / "dota2" / "bots"
    target = game / "game" / "dota" / "scripts" / "vscripts" / "bots" if game else None
    ready = {
        "dota2_installed": str(game) if game else None,
        "our_bots": sorted(p.name for p in bots_src.glob("*.lua")),
        "bots_copied": bool(
            target and all((target / p.name).exists() for p in bots_src.glob("*.lua"))
        ),
        "copy_step": "python devtools/windows_pc/prepare_game.py dota2-install-bots (backs up what is there)",
    }
    steps = []
    if not game:
        steps += ["Install Steam (store.steampowered.com) and sign in with your Steam account.",
                  f"In Steam: Settings > Storage > add drive E: (Steam makes {GAMES / 'SteamLibrary'}).",
                  "Install Dota 2 (free) choosing that E: library, start it once, then close it."]  # fmt: skip
    steps += [
        "Tell Claude 'Dota 2 ready': it copies our bot scripts into the game.",
        "In Dota 2 add -console to the launch options (Steam > Dota 2 > Properties).",
        "Play > Custom Lobbies > Create: server location Local Host, Radiant bots = Local Dev Script, "
        "Dire bots = Hard, fill empty slots with bots, Start. (Local lobby: no matchmaking, nothing ranked.)",
    ]
    return with_drive_note(
        {"game": "dota2", "ready": ready, "owner_steps": steps}, game
    )


def dota2_install_bots() -> dict:
    game = dota_folder()
    if not game:
        raise SystemExit(
            "Dota 2 is not installed yet (owner: install it from Steam first)"
        )
    src = REPO / "devtools" / "dota2" / "bots"
    dst = game / "game" / "dota" / "scripts" / "vscripts" / "bots"
    backup = None
    if dst.exists() and any(dst.iterdir()):
        backup = dst.with_name("bots.before-botmmo")
        if not backup.exists():
            shutil.copytree(dst, backup)
    dst.mkdir(parents=True, exist_ok=True)
    copied = []
    for f in src.glob("*.lua"):
        shutil.copy2(f, dst / f.name)
        copied.append(f.name)
    return {"copied": copied, "to": str(dst), "backup": str(backup) if backup else None}


# ---------- Beyond All Reason (Recoil engine) ----------
def bar_folder() -> Path | None:
    for p in (GAMES / "Beyond-All-Reason", LOCAL / "Programs" / "Beyond-All-Reason"):
        if p.exists():
            return p
    return None


def bar_engine(root: Path | None) -> Path | None:
    if not root:
        return None
    hits = sorted(glob.glob(str(root / "data" / "engine" / "*" / "spring.exe")))
    return Path(hits[-1]) if hits else None


AI_VS_AI = """[GAME]
{{
\tMapName={map};
\tGameType={game};
\tIsHost=1;
\tOnlyLocal=1;
\tMyPlayerName=Watcher;
\tHostIP=127.0.0.1;
\tHostPort=0;
\tStartPosType=2;
\t[PLAYER0]
\t{{
\t\tName=Watcher;
\t\tSpectator=1;
\t\tTeam=0;
\t}}
\t[AI0]
\t{{
\t\tName={ai_a};
\t\tShortName={ai_a};
\t\tTeam=0;
\t\tHost=0;
\t}}
\t[AI1]
\t{{
\t\tName={ai_b};
\t\tShortName={ai_b};
\t\tTeam=1;
\t\tHost=0;
\t}}
\t[TEAM0]
\t{{
\t\tTeamLeader=0;
\t\tAllyTeam=0;
\t\tSide=Armada;
\t}}
\t[TEAM1]
\t{{
\t\tTeamLeader=0;
\t\tAllyTeam=1;
\t\tSide=Cortex;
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
\t}}
}}
"""


def bar_script(out: Path, map_name: str, game: str, ai_a: str, ai_b: str) -> dict:
    """An offline AI-vs-AI skirmish script for spring.exe (we only watch; spectator, no network, no account)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        AI_VS_AI.format(map=map_name, game=game, ai_a=ai_a, ai_b=ai_b), encoding="utf-8"
    )
    return {"script": str(out), "map": map_name, "game": game, "ais": [ai_a, ai_b]}


def status_beyond_all_reason() -> dict:
    root = bar_folder()
    engine = bar_engine(root)
    ready = {
        "bar_installed": str(root) if root else None,
        "engine": str(engine) if engine else None,
        "headless_engine": str(engine.with_name("spring-headless.exe"))
        if engine and engine.with_name("spring-headless.exe").exists()
        else None,  # fmt: skip
        "skirmish": "prepare_game.py bar-script: AI vs AI (BARb vs SimpleAI), we spectate, offline",
    }
    steps = []
    if not root:
        steps += ["Download the official Windows installer from beyondallreason.info and run it (free, open source); "
                  f"choose the install folder {GAMES / 'Beyond-All-Reason'}.",
                  "Start Beyond All Reason once and let it download the game and maps; a free BAR account is only "
                  "needed for online play, which we do not use."]  # fmt: skip
    steps.append(
        "Tell Claude 'BAR ready': it writes the skirmish script, starts an AI vs AI match and records it."
    )
    return with_drive_note(
        {"game": "beyond_all_reason", "ready": ready, "owner_steps": steps}, root
    )


STATUS = {
    "rocket_league": status_rocket_league,
    "dota2": status_dota2,
    "beyond_all_reason": status_beyond_all_reason,
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status")
    s.add_argument("game", choices=[*STATUS, "all"])
    sub.add_parser("dota2-install-bots")
    b = sub.add_parser("bar-script")
    b.add_argument("--out", required=True)
    b.add_argument("--map", default="Red Comet Remake 1.8")
    b.add_argument("--game", default="rapid://byar:test")
    b.add_argument("--ai-a", default="BARb")
    b.add_argument("--ai-b", default="SimpleAI")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        games = list(STATUS) if a.game == "all" else [a.game]
        print(json.dumps([STATUS[g]() for g in games], indent=1))
    elif a.cmd == "dota2-install-bots":
        print(json.dumps(dota2_install_bots(), indent=1))
    else:
        print(
            json.dumps(bar_script(Path(a.out), a.map, a.game, a.ai_a, a.ai_b), indent=1)
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
