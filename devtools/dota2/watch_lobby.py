"""Watch local Dota 2 bot lobbies on the owner's PC: record each match and write its result (no input to the game).

Dota started with -console -condebug writes one log per match, console.<match_id>.log, next to console.log. This
script waits for a new match log, starts game_record.py on the "Dota 2" window, waits for the post-game state, reads
the winner from the signout lines and appends one JSON line per match:

    python devtools/dota2/watch_lobby.py --out docs/dota2-results/baseline-valve-hard.jsonl --label baseline \
        --radiant "Valve default bots (Hard)" --dire "Valve default bots (Hard)" --games 1 --record-dir E:/botmmo-footage/dota2

The video keeps recording until --record-max seconds; trim it afterwards with the match's start/end times in the line.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

DOTA_LOGS = Path(r"H:\SteamLibrary\steamapps\common\dota 2 beta\game\dota")
HERE = Path(__file__).resolve()
RECORDER = HERE.parents[1] / "windows_pc" / "game_record.py"
STAMP = re.compile(r"^(\d\d/\d\d \d\d:\d\d:\d\d)")


def match_logs(folder: Path) -> dict:
    return {
        p: p.stat().st_mtime
        for p in folder.glob("console.*.log")
        if re.fullmatch(r"console\.\d+\.log", p.name)
    }


def parse_match(text: str) -> dict:
    """Winner, length, kills and heroes from one match log; over=False until the post-game state."""
    out = {"over": "DOTA_GAMERULES_STATE_POST_GAME" in text}
    m = re.search(r"Match signout:\s+duration = (\d+).*?Winning team = (\d+)", text)
    w = re.search(r"winning_team: DOTA_GC_TEAM_(GOOD|BAD)_GUYS", text)
    if w:
        out["winner"] = "radiant" if w.group(1) == "GOOD" else "dire"
    elif m:
        out["winner"] = {"0": "radiant", "1": "dire"}.get(m.group(2))
    if m:
        out["duration_s"] = int(m.group(1))
    for key in ("radiant_kills", "dire_kills", "radiant_lead"):
        k = re.findall(rf"^{key}: (-?\d+)", text, re.M)
        if k:
            out[key + ("_at_end" if key == "radiant_lead" else "")] = int(k[-1])
    out["heroes"] = sorted({h for h in re.findall(r"npc_dota_hero_([a-z_]+)", text)})
    for state, key in (("DOTA_GAMERULES_STATE_GAME_IN_PROGRESS", "started"),
                       ("DOTA_GAMERULES_STATE_POST_GAME", "ended")):  # fmt: skip
        line = next(
            (ln for ln in text.splitlines() if state in ln and STAMP.match(ln)), None
        )
        if line:
            out[key] = STAMP.match(line).group(1)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--logs", default=str(DOTA_LOGS))
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="baseline")
    ap.add_argument("--radiant", required=True)
    ap.add_argument("--dire", required=True)
    ap.add_argument("--games", type=int, default=1)
    ap.add_argument("--record-dir", default=None)
    ap.add_argument("--record-max", type=float, default=3600)
    ap.add_argument("--wait-hours", type=float, default=6)
    a = ap.parse_args(argv)
    folder, out = Path(a.logs), Path(a.out)
    seen = match_logs(folder)
    deadline = time.time() + a.wait_hours * 3600
    done = 0
    while done < a.games and time.time() < deadline:
        new = [p for p in match_logs(folder) if p not in seen]
        if not new:
            time.sleep(10)
            continue
        log = max(new, key=lambda p: p.stat().st_mtime)
        seen[log] = log.stat().st_mtime
        match_id = log.stem.split(".")[1]
        print(f"match {match_id} found", flush=True)
        rec = None
        video = None
        if a.record_dir:
            video = Path(a.record_dir) / f"{a.label}-{match_id}.mp4"
            video.parent.mkdir(parents=True, exist_ok=True)
            rec = subprocess.Popen([sys.executable, str(RECORDER), "--title", "Dota 2", "--exe", "dota2.exe", "--seconds",
                                    str(a.record_max), "--out", str(video)])  # fmt: skip
        while time.time() < deadline:
            res = parse_match(log.read_text(encoding="utf-8", errors="replace"))
            if res["over"] and res.get("winner"):
                break
            time.sleep(20)
        else:
            res = {"over": False}
        row = {"label": a.label, "match_id": int(match_id), "date": time.strftime("%Y-%m-%d"),
               "radiant": a.radiant, "dire": a.dire, **{k: v for k, v in res.items() if k != "over"},
               "source": log.name, "video": str(video) if video else None}  # fmt: skip
        if not res["over"]:
            row["error"] = "no post-game state before the deadline"
        with out.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)
        if rec:
            row["recorder_running"] = rec.poll() is None
        done += 1
    return 0 if done == a.games else 1


if __name__ == "__main__":
    sys.exit(main())
