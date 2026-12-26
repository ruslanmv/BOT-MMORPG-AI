"""A series of offline RLBot v5 matches that end by themselves and write one result line each (docs/rocket-league-task.md).

    .dev-data\\sims\\venv-rlbot\\Scripts\\python devtools\\rlbot\\v5\\series.py --a bot.toml --b psyonix_pro.toml \
        --map Stadium_P --matches 10 --out E:/botmmo-results/rl/baseline-pro-vs-pro.jsonl

Side A alternates blue/orange (match 1 blue, 2 orange, ...). The score comes from the game's own packet when the match
phase is Ended (no video, no person needed); a match that does not end within --timeout real seconds, or crashes, is
written as an error, never as a result. Replays are saved by the game (auto_save_replay). Local offline matches only:
RLBot starts Rocket League with its bot setting, which disables online play.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PSYONIX = {"psyonix_pro.toml", "psyonix_allstar.toml", "psyonix_rookie.toml"}


def car_block(config: str, team: int) -> str:
    """One [[cars]] entry in RLBot v5's format: type "RLBot" or "Psyonix" (capitalised, as the v5 wiki and the official
    example write it; lowercase made the server ignore the match silently), skill on the car for Psyonix bots."""
    path = (HERE / config).resolve().as_posix()
    if Path(config).name in PSYONIX:
        skill = next((ln.split("=")[1].strip().strip('"') for ln in (HERE / config).read_text(encoding="utf-8").splitlines()
                      if ln.strip().startswith("skill")), "Pro")  # fmt: skip
        return f'[[cars]]\nteam = {team}\ntype = "Psyonix"\nskill = "{skill}"\nconfig_file = "{path}"\n'
    return f'[[cars]]\nteam = {team}\ntype = "RLBot"\nconfig_file = "{path}"\n'


def match_toml(
    a: str, b: str, game_map: str, a_team: int, length: str = "FiveMinutes"
) -> str:
    first, second = (a, b) if a_team == 0 else (b, a)
    return f"""[rlbot]
launcher = "Epic"
auto_start_agents = true
wait_for_agents = true

[match]
game_mode = "Soccar"
game_map_upk = "{game_map}"
skip_replays = false
start_without_countdown = false
existing_match_behavior = "Restart"
enable_rendering = false
enable_state_setting = false
auto_save_replay = true

[mutators]
match_length = "{length}"

{car_block(first, 0)}
{car_block(second, 1)}"""


def result_row(packet, a_team: int, meta: dict) -> dict:
    scores = {t.team_index: t.score for t in packet.teams}
    gf, ga = scores.get(a_team, 0), scores.get(1 - a_team, 0)
    mi = packet.match_info
    return {**meta, "a_team": a_team, "goals_for": gf, "goals_against": ga,
            "won": gf > ga, "winner": "A" if gf > ga else ("B" if ga > gf else "draw"),
            "overtime": bool(mi.is_overtime), "game_seconds": round(float(mi.seconds_elapsed), 1)}  # fmt: skip


def play_one(mm, toml: Path, timeout: float):
    from rlbot import flat

    mm.start_match(toml, wait_for_start=True)
    t0 = time.time()
    while time.time() - t0 < timeout:
        mm.rlbot_interface.handle_incoming_messages(blocking=True)
        p = mm.packet
        if p is not None and p.match_info.match_phase == flat.MatchPhase.Ended:
            return p
    return None


def newest_replay() -> str | None:
    demos = (
        Path.home() / "Documents" / "My Games" / "Rocket League" / "TAGame" / "Demos"
    )
    files = (
        sorted(demos.glob("*.replay"), key=lambda f: f.stat().st_mtime)
        if demos.exists()
        else []
    )
    return files[-1].name if files else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--a",
        required=True,
        help="side A config (bot toml or psyonix_*.toml), relative to this folder",
    )
    ap.add_argument("--b", required=True)
    ap.add_argument("--map", default="Stadium_P")
    ap.add_argument("--matches", type=int, default=10)
    ap.add_argument(
        "--start",
        type=int,
        default=1,
        help="number of the first match (to resume a series)",
    )
    ap.add_argument("--timeout", type=float, default=900, help="real seconds per match")
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--server",
        default=None,
        help="RLBotServer.exe matching the rlbot Python package (default: RLBot's own copy)",
    )
    a = ap.parse_args(argv)
    from rlbot.managers import MatchManager

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # one server only: start_match() starts it when needed (calling ensure_server_started here as well launched two)
    mm = MatchManager(Path(a.server)) if a.server else MatchManager()
    try:
        for n in range(a.start, a.start + a.matches):
            a_team = 0 if n % 2 == 1 else 1
            toml = out.parent / f"{out.stem}-m{n}.toml"
            toml.write_text(match_toml(a.a, a.b, a.map, a_team), encoding="utf-8")
            meta = {"match": n, "arena": a.map, "a": a.a, "b": a.b}
            before = newest_replay()
            try:
                packet = play_one(mm, toml, a.timeout)
                row = result_row(packet, a_team, meta) if packet else {**meta, "a_team": a_team, "won": None,
                                                                          "error": "match did not end in time"}  # fmt: skip
            except Exception as e:  # a crash is recorded, never dropped
                row = {
                    **meta,
                    "a_team": a_team,
                    "won": None,
                    "error": f"{type(e).__name__}: {e}",
                }
            after = newest_replay()
            row["replay"] = after if after != before else None
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            print(json.dumps(row), flush=True)
            mm.stop_match()
            time.sleep(5)
    finally:
        mm.shut_down()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
