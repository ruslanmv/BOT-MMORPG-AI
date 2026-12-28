"""How is the game going, in one line? Reads what a round already wrote down and says only what matters: how good, what cost the most
time, better or worse than before. Reads only, no keys, no pictures, no game memory. Everything is worked out on the PC.

    python devtools/run_watch/watch.py round --minutes 30 [--runs FOLDER] [--save]    one line for the round (under 700 characters)
    python devtools/run_watch/watch.py alarm --minutes 3                             prints only when somebody must act now
    python devtools/run_watch/watch.py show RUN PROBLEM                              at most 25 rows round the worst moment

Problems, in seconds of walking time lost (one second belongs to one problem only, the first that fits):
  stuck       keys down for 10 s and less than 3 pixels further on the small map
  zigzag      four or more changes of way of 60 degrees and more within 10 s
  circles     30 s of walking that end near where they began, nothing new
  old_ground  45 s without a new square
  paused      no walking row for more than 6 s: getting off a rock, the big map, a fight
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / ".dev-data" / "game_sessions"
AUDIT = ROOT / ".dev-data" / "pc_control" / "audit.jsonl"
FIGHTS = ROOT / ".dev-data" / "hunt" / "fights.jsonl"
HISTORY = ROOT / ".dev-data" / "run_watch" / "rounds.jsonl"
PROBLEMS = ("stuck", "zigzag", "circles", "old_ground")
LOOK_AT = {
    "stuck": "way_out, leave.py, memory.Corner",
    "zigzag": "explore_live.choose, frontier",
    "circles": "explore_live.frontier, map_goal",
    "old_ground": "map_goal, teleport.py",
    "paused": "leave.py, teleport.py",
    "marks_lost": "night/hunt_levelup.py",
    "chests_lost": "chest_marker.py, night/hunt_levelup.py",
}
MOST_CHARS = 700


def lines(f: Path) -> list:
    out = []
    if f.exists():
        for x in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(x)
            except ValueError:  # the last line may be half written
                continue
            if isinstance(r, dict):
                out.append(r)
    return out


def _off(a, b) -> float:
    return abs((a - b + 180) % 360 - 180)


def walking(rows: list) -> dict:
    """Seconds lost per problem and the worst moment of each, from a run's steps.jsonl."""
    rs = [r for r in rows if "at" in r and "way" in r and "t" in r]
    n = len(rs)
    mark, paused = [None] * n, []
    for i in range(1, n):
        if rs[i]["t"] - rs[i - 1]["t"] > 6:
            paused.append((rs[i]["t"] - rs[i - 1]["t"], i - 1))

    def window(i, seconds):
        """Last row of the window that begins at i, or None when it is cut off or she paused in it."""
        j = i
        while j + 1 < n and rs[j]["t"] - rs[i]["t"] < seconds:
            if rs[j + 1]["t"] - rs[j]["t"] > 6:
                return None
            j += 1
        return j if rs[j]["t"] - rs[i]["t"] >= seconds else None

    def tells(name, i, j) -> bool:
        w = rs[i : j + 1]
        net = math.dist(w[0]["at"], w[-1]["at"])
        new = w[-1].get("squares", 0) - w[0].get("squares", 0)
        if name == "stuck":
            return net < 3 and sum(bool(r.get("keys")) for r in w) >= 0.8 * len(w)
        if name == "zigzag":
            return sum(_off(a["way"], b["way"]) >= 60 for a, b in zip(w, w[1:])) >= 4
        if name == "circles":
            some = w[::3] + [w[-1]]  # every 3 s: small reading errors are no way walked
            path = sum(math.dist(a["at"], b["at"]) for a, b in zip(some, some[1:]))
            return path >= 20 and net < 0.3 * path and new <= 0
        return new <= 0

    for name, seconds in zip(PROBLEMS, (10, 10, 30, 45)):
        for i in range(n):
            j = window(i, seconds)
            if j is not None and tells(name, i, j):
                for k in range(i, j + 1):
                    mark[k] = mark[k] or name
    out = {}
    i = 0
    while i < n:
        j = i
        while j + 1 < n and mark[j + 1] == mark[i] and rs[j + 1]["t"] - rs[j]["t"] <= 6:
            j += 1
        if mark[i]:
            p = out.setdefault(mark[i], {"s": 0.0, "n": 0, "worst_s": 0.0})
            took = rs[j]["t"] - rs[i]["t"]
            p["s"], p["n"] = p["s"] + took, p["n"] + 1
            if took >= p["worst_s"]:
                p.update(worst_s=took, t=rs[i]["t"], at=rs[i]["at"])
        i = j + 1
    if paused:
        took, i = max(paused)
        out["paused"] = {"s": sum(p[0] for p in paused), "n": len(paused), "worst_s": took, "t": rs[i]["t"], "at": rs[i]["at"]}  # fmt: skip
    return out


def ended(run: Path) -> dict:
    f = run / "log.txt"
    if not f.exists():
        return {}
    for x in reversed(f.read_text(encoding="utf-8", errors="replace").splitlines()):
        if x.startswith('{"stopped"'):
            try:
                return json.loads(x)
            except ValueError:
                return {}
    return {}


def one_run(run: Path) -> dict:
    rows, end = lines(run / "steps.jsonl"), ended(run)
    walk = [r for r in rows if "at" in r]
    health = [r["health"] for r in walk if r.get("health") is not None]
    minutes = end.get("minutes") or ((walk[-1]["t"] - walk[0]["t"]) / 60 if len(walk) > 1 else 0.0)  # fmt: skip
    new = end.get("new_squares_this_run")
    if new is None:
        new = walk[-1].get("squares", 0) - walk[0].get("squares", 0) if walk else 0
    return {"run": run.name, "minutes": minutes, "new": new, "climbs": end.get("climbs") or 0, "lost": walking(rows),
            "low": min(health, default=None), "stopped": str(end.get("stopped") or "still running")}  # fmt: skip


def when(r: dict):
    try:
        return datetime.fromisoformat(r["ts"])
    except (KeyError, TypeError, ValueError):
        return None


def tail(f: Path, since: datetime, most_bytes: int = 4_000_000) -> list:
    """The helper's log since then, without reading months of it."""
    if not f.exists():
        return []
    with f.open("rb") as h:
        h.seek(0, 2)
        size = h.tell()
        h.seek(max(0, size - most_bytes))
        text = h.read().decode("utf-8", errors="replace").splitlines()
    out = []
    for x in text[1 if size > most_bytes else 0 :]:
        if '"screenshot"' in x:
            continue
        try:
            r = json.loads(x)
        except ValueError:
            continue
        t = when(r)
        if t and t >= since:
            out.append(r | {"when": t})
    return out


def episodes(log: list, words: str, reached, within: float, apart: float = 15.0) -> tuple:
    """(how often she went for it, how often she got there). Turns less than ``apart`` seconds apart are one try."""
    turns = [r["when"] for r in log if words in str(r.get("why", ""))]
    tries = [[turns[0], turns[0]]] if turns else []
    for t in turns[1:]:
        if (t - tries[-1][1]).total_seconds() <= apart:
            tries[-1][1] = t
        else:
            tries.append([t, t])
    good = [r["when"] for r in log if reached(r)]
    end = [b + timedelta(seconds=within) for _, b in tries]
    return len(tries), sum(any(a <= t <= e for t in good) for (a, _), e in zip(tries, end))  # fmt: skip


def hunting(log: list, fights: list) -> dict:
    attack = lambda r: "attack" in str(r.get("why", "")) or "combo" in str(r.get("why", ""))  # noqa: E731
    f_key = lambda r: "pick up (chest" in str(r.get("why", ""))  # noqa: E731
    m, m_ok = episodes(log, "turn to the red mark", attack, 20)
    c, c_ok = episodes(log, "turn to the chest marker", f_key, 40)
    won = [f for f in fights if str(f.get("end", "")).startswith("won")]
    return {"marks": m, "marks_fought": m_ok, "chest_tries": c, "chests_opened": c_ok, "fights": len(fights), "won": len(won),
            "won_hit_seen": sum(bool(f.get("hit_seen")) for f in won)}  # fmt: skip


def version() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return ""


def join(runs: list, hunt: dict) -> dict:
    minutes = sum(r["minutes"] for r in runs)
    lost = {}
    for r in runs:
        for k, p in r["lost"].items():
            q = lost.setdefault(k, {"s": 0.0, "n": 0, "worst_s": -1.0})
            q["s"], q["n"] = q["s"] + p["s"], q["n"] + p["n"]
            if p["worst_s"] > q["worst_s"]:
                q.update(worst_s=p["worst_s"], t=p["t"], at=p["at"], run=r["run"])
    lows = [r["low"] for r in runs if r["low"] is not None]
    return {"runs": len(runs), "minutes": round(minutes, 1), "new": sum(r["new"] for r in runs), "climbs": sum(r["climbs"] for r in runs),
            "per_minute": round(sum(r["new"] for r in runs) / minutes, 1) if minutes else None, "low": min(lows, default=None),
            "bad_ends": [f"{r['run']}: {r['stopped'][:60]}" for r in runs if not r["stopped"].startswith(("time is up", "teleported", "still"))],
            "lost": lost} | hunt  # fmt: skip


def against(now: dict, before: list) -> str:
    """Better or worse than the last rounds? Only with enough walking, and only when it is outside what the rounds differ anyway."""
    old = [b["per_minute"] for b in before[-10:] if b.get("per_minute") is not None and b.get("minutes", 0) >= 5]  # fmt: skip
    if now["per_minute"] is None or now["minutes"] < 5 or len(old) < 3:
        return "too little to compare"
    if now["per_minute"] > max(old):
        return f"best of {len(old) + 1} rounds"
    if now["per_minute"] < min(old):
        return f"worst of {len(old) + 1} rounds"
    return f"as usual ({min(old)}-{max(old)}, middle {statistics.median(old)})"


def say(d: dict, compared: str) -> str:
    """One line, the most costly problems first."""
    walk = max(1.0, d["minutes"] * 60)
    worst = sorted(d["lost"].items(), key=lambda x: -x[1]["s"])
    bad = [f"{k} {p['s']:.0f}s={100 * p['s'] / walk:.0f}% in {p['n']} (worst {p['worst_s']:.0f}s {p['run']}@{p['t']:.0f})" for k, p in worst if p["s"] >= 0.03 * walk][:3]  # fmt: skip
    out = f"v{d.get('version', '')} {d['runs']} runs {d['minutes']} min | new {d['new']} = {d['per_minute']}/min, {compared} | climbs {d['climbs']} | lowest health {d['low']}"  # fmt: skip
    if d.get("marks") or d.get("fights") or d.get("chest_tries"):
        out += f" | marks {d['marks']} -> fights {d['marks_fought']} | fights {d['fights']} won {d['won']} (hit seen {d['won_hit_seen']}) | chests {d['chest_tries']} -> F at a chest {d['chests_opened']}"  # fmt: skip
    out += " | LOST: " + ("; ".join(bad) or "nothing big")
    first = worst[0][0] if bad else None
    if first:
        out += f" | look at: {LOOK_AT[first]}"
    if d["bad_ends"]:
        out += " | ENDS: " + "; ".join(d["bad_ends"][:2])
    return out[:MOST_CHARS]


def recent(folder: Path, since: datetime) -> list:
    return [f.parent for f in sorted(folder.glob("*/steps.jsonl")) if datetime.fromtimestamp(f.stat().st_mtime) >= since]  # fmt: skip


def a_round(a, now=None) -> dict:
    since = (now or datetime.now()) - timedelta(minutes=a.minutes)
    fights = [f for f in lines(a.fights) if _fight_time(f) is not None and _fight_time(f) >= since]  # fmt: skip
    d = join([one_run(r) for r in recent(a.runs, since)], hunting(tail(a.audit, since), fights))  # fmt: skip
    return {"at": f"{now or datetime.now():%Y-%m-%dT%H:%M}", "version": version()} | d


def _fight_time(f: dict):
    for k in ("at", "ts", "time", "start"):
        v = f.get(k)
        try:
            return datetime.fromtimestamp(v) if isinstance(v, (int, float)) and v > 1e9 else datetime.fromisoformat(v)  # fmt: skip
        except (TypeError, ValueError):
            continue
    return None


def alarm(d: dict) -> str:
    """Only what cannot wait for the end of the round."""
    if d["low"] is not None and d["low"] < 0.25:
        return f"ALARM: health was down to {d['low']}"
    bad = [e for e in d["bad_ends"] if re.search(r"fallen|error|helper|switched character", e)]  # fmt: skip
    if bad:
        return "ALARM: " + bad[-1]
    p = d["lost"].get("stuck")
    if p and p["worst_s"] >= 60:
        return f"ALARM: stuck for {p['worst_s']:.0f}s in {p['run']} at {p['t']:.0f}s"
    return ""


def show(run: Path, problem: str, most: int = 25) -> list:
    rows = [r for r in lines(run / "steps.jsonl") if "at" in r]
    p = walking(rows).get(problem)
    if not p:
        return [f"no {problem} in {run.name}"]
    near = [r for r in rows if p["t"] - 5 <= r["t"] <= p["t"] + p["worst_s"] + 5]
    near = near[:: max(1, math.ceil(len(near) / (most - 1)))]
    return ["   t  way cam keys    at            squares health says target"] + [
        f"{r['t']:5.0f} {r['way']:4} {round(r.get('camera') or 0):3} {str(r.get('keys')):6} {str(r['at']):14} {r.get('squares')} {r.get('health')} {str(r.get('detect'))[:22]} {r.get('target')}"
        for r in near
    ]  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("round", "alarm", "show"))
    ap.add_argument("run", nargs="?")
    ap.add_argument("problem", nargs="?")
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--runs", type=Path, default=RUNS)
    ap.add_argument("--audit", type=Path, default=AUDIT)
    ap.add_argument("--fights", type=Path, default=FIGHTS)
    ap.add_argument("--history", type=Path, default=HISTORY)
    ap.add_argument("--save", action="store_true", help="keep this round, later rounds are compared with it")  # fmt: skip
    a = ap.parse_args(argv)
    if a.what == "show":
        if not a.run or not a.problem:
            ap.error("show RUN PROBLEM")
        print("\n".join(show(a.runs / Path(a.run).name, a.problem)))
        return 0
    d = a_round(a)
    if a.what == "alarm":
        said = alarm(d)
        if said:
            print(said)
        return 1 if said else 0
    print(say(d, against(d, lines(a.history))))
    if a.save and d["runs"]:
        a.history.parent.mkdir(parents=True, exist_ok=True)
        with a.history.open("a", encoding="utf-8") as f:
            f.write(json.dumps(d) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
