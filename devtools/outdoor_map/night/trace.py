"""What did she do, and where did it go wrong? A filter over the helper's own log of every key, click and turn, each with its reason
(.dev-data/pc_control/audit.jsonl), plus the hunt's fights. Reads only; dev only (the owner asked for it on 2026-12-28).

    python devtools/outdoor_map/night/trace.py [--minutes 10] [--what chest,mark,fight,loot,heal,move,character,all] [--issues]

--what  shows the timeline of those topics only (comma separated; "all" for everything but pictures).
--issues  adds a short list of things that look wrong, with their times:
  chest_given_up      she turned to a chest marker and no F followed within 40 s
  mark_not_reached    she followed a red mark three times in a row and no fight started within 20 s
  spinning            four or more turns within 10 s without walking in between
  standing            no key at all for 20 s while the loop was running
  healer_in_front     the healer was put in front and the fighter not back within 30 s
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AUDIT = ROOT / ".dev-data" / "pc_control" / "audit.jsonl"
TOPICS = {
    "chest": ("chest",),
    "mark": ("red mark", "to the enemy", "too far to read"),
    "fight": ("attack", "combo", "skill", "enemy", "get away", "fight"),
    "loot": ("pick up", "drops", "take it"),
    "heal": ("heal", "statue"),
    "move": ("run on", "new direction", "walk", "step", "look around", "explore:"),
    "character": ("fighter", "healer", "in front"),
}


def rows(path: Path, since: datetime) -> list:
    out = []
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"screenshot"' in line:
                continue
            try:
                r = json.loads(line)
                t = datetime.fromisoformat(r["ts"])
            except (ValueError, KeyError):
                continue
            if t >= since:
                r["t"] = t
                out.append(r)
    return out


def topic(r: dict) -> str:
    why = str(r.get("why", "")).lower()
    for name, words in TOPICS.items():
        if any(w in why for w in words):
            return name
    return "other"


def issues(rs: list) -> list:
    found = []
    for i, r in enumerate(rs):
        why = str(r.get("why", ""))
        if "turn to the chest marker" in why and not (
            i and "chest marker" in str(rs[i - 1].get("why", ""))
        ):
            later = [x for x in rs[i:] if x["t"] - r["t"] <= timedelta(seconds=40)]
            if not any(
                x.get("action") == "key" and x.get("key") == "f" for x in later
            ):
                found.append(
                    (
                        r["t"],
                        "chest_given_up",
                        "turned to a chest marker, no F within 40 s",
                    )
                )
        if "turn to the red mark" in why:
            prev = [
                x
                for x in rs[max(0, i - 8) : i]
                if "turn to the red mark" in str(x.get("why", ""))
            ]
            later = [x for x in rs[i:] if x["t"] - r["t"] <= timedelta(seconds=20)]
            if len(prev) >= 2 and not any(
                "attack" in str(x.get("why", "")) or "combo" in str(x.get("why", ""))
                for x in later
            ):
                found.append(
                    (
                        r["t"],
                        "mark_not_reached",
                        "followed red marks 3 times, no fight within 20 s",
                    )
                )
        if r.get("action") == "mouse":
            near = [
                x for x in rs[i : i + 8] if x["t"] - r["t"] <= timedelta(seconds=10)
            ]
            turns = [x for x in near if x.get("action") == "mouse"]
            walks = [
                x
                for x in near
                if x.get("action") in ("hold", "drive") and "w" in (x.get("keys") or [])
            ]
            if len(turns) >= 4 and not walks:
                found.append(
                    (r["t"], "spinning", f"{len(turns)} turns in 10 s without walking")
                )
        if i and r["t"] - rs[i - 1]["t"] > timedelta(seconds=20):
            found.append(
                (
                    rs[i - 1]["t"],
                    "standing",
                    f"no key for {int((r['t'] - rs[i - 1]['t']).total_seconds())} s",
                )
            )
        if r.get("action") == "key" and r.get("key") == "4":
            later = [x for x in rs[i + 1 :] if x["t"] - r["t"] <= timedelta(seconds=30)]
            if not any(
                x.get("action") == "key" and x.get("key") == "1" for x in later
            ):
                found.append(
                    (
                        r["t"],
                        "healer_in_front",
                        "slot 4 in front, the fighter not back within 30 s",
                    )
                )
    seen, out = set(), []
    for t, kind, text in found:  # one line per kind and 10 seconds
        key = (kind, t.replace(second=t.second // 10 * 10, microsecond=0))
        if key not in seen:
            seen.add(key)
            out.append((t, kind, text))
    return out


def fights(since: datetime) -> list:
    f = ROOT / ".dev-data" / "hunt" / "fights.jsonl"
    if not f.exists() or datetime.fromtimestamp(f.stat().st_mtime) < since:
        return []
    return [
        json.loads(x)
        for x in f.read_text(encoding="utf-8").splitlines()[-20:]
        if x.strip()
    ]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--what", default="all")
    ap.add_argument("--issues", action="store_true")
    ap.add_argument("--audit", type=Path, default=AUDIT)
    a = ap.parse_args(argv)
    since = datetime.now() - timedelta(minutes=a.minutes)
    rs = rows(a.audit, since)
    want = set(TOPICS) | {"other"} if a.what == "all" else set(a.what.split(","))
    counts = {}
    for r in rs:
        k = topic(r)
        counts[k] = counts.get(k, 0) + 1
        if k in want:
            what = (
                r.get("key")
                or "+".join(r.get("keys") or [])
                or (f"dx {r.get('dx')}" if r.get("action") == "mouse" else "")
            )
            print(
                f"{r['t']:%H:%M:%S}  {k:9} {r.get('action', ''):6} {what:10} {r.get('why', '')}"
            )
    print("\nper topic:", json.dumps(counts))
    if a.issues:
        found = issues(rs)
        print(f"\nissues ({len(found)}):")
        for t, kind, text in found:
            print(f"{t:%H:%M:%S}  {kind:18} {text}")
    fs = fights(since)
    if fs:
        print("\nlast fights:", json.dumps(fs[-5:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
