"""Physics without learning, checked on the recorded Genshin runs (notes only; nothing plays, nothing steers). The owner's / BOT's plan,
2026-12-29:
  speed     distance = speed x time: her place on the small map 2 s ahead from her last second of movement, against "she stays put"
  still     keys pressed but no movement for 1 s: a stuck signal; how early before today's incident, and how many false alarms
  memory    the same wall is still there: incidents that repeat an earlier one of the same run at the same place (6 map px) in the same
            direction (45 deg) — the ones remembering failed tries would have prevented

    python devtools/learning_lab/physics_checks.py --runs .dev-data/game_sessions [--since explore-12272]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

MOVE_KEYS = {"w", "a", "s", "d"}


def lines(f: Path) -> list:
    return (
        [
            json.loads(x)
            for x in f.read_text(encoding="utf-8", errors="replace").splitlines()
            if x.strip()
        ]
        if f.exists()
        else []
    )


def at_time(notes: list, t: float):
    ts = np.array([n["t"] for n in notes])
    k = int(np.abs(ts - t).argmin())
    return notes[k] if abs(ts[k] - t) <= 1.5 else None


def run_checks(run: Path) -> dict:
    notes = [
        n for n in lines(run / "steps.jsonl") if n.get("at") and n.get("t") is not None
    ]
    inc = lines(run / "not_walking.jsonl")
    out = {
        "speed": [],
        "stay": [],
        "flags": [],
        "incidents": [n["t"] for n in inc],
        "repeats": 0,
        "minutes": 0.0,
    }
    if len(notes) < 5:
        return out
    out["minutes"] = (notes[-1]["t"] - notes[0]["t"]) / 60
    for i, n in enumerate(notes):
        prev = at_time(notes, n["t"] - 1.0)
        fut = at_time(notes, n["t"] + 2.0)
        keys = set(str(n.get("keys") or "").split("+"))
        if prev is None or prev is n:
            continue
        dt = n["t"] - prev["t"]
        p, q = np.array(n["at"], float), np.array(prev["at"], float)
        if fut is not None and fut is not n and keys & MOVE_KEYS and dt > 0:
            v = (p - q) / dt
            real = np.array(fut["at"], float)
            out["speed"].append(float(np.hypot(*(p + v * (fut["t"] - n["t"]) - real))))
            out["stay"].append(float(np.hypot(*(p - real))))
        if keys & MOVE_KEYS and dt >= 0.8 and np.hypot(*(p - q)) < 0.5:
            out["flags"].append(n["t"])
    seen = []
    for e in inc:
        s = at_time(notes, e["t"])
        if s is None or s.get("way") is None:
            continue
        here, way = np.array(s["at"], float), float(s["way"])
        if any(
            np.hypot(*(here - h)) <= 6 and abs((way - w + 180) % 360 - 180) <= 45
            for h, w in seen
        ):
            out["repeats"] += 1
        seen.append((here, way))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--since", default="explore-12272")
    a = ap.parse_args(argv)
    runs = sorted(
        d
        for d in a.runs.glob("explore-*")
        if d.name >= a.since and (d / "steps.jsonl").exists()
    )
    speed, stay, leads, hits, flags_far, incidents, repeats, minutes = (
        [],
        [],
        [],
        0,
        0,
        0,
        0,
        0.0,
    )
    for r in runs:
        c = run_checks(r)
        speed += c["speed"]
        stay += c["stay"]
        minutes += c["minutes"]
        repeats += c["repeats"]
        incidents += len(c["incidents"])
        for t in c["incidents"]:
            before = [f for f in c["flags"] if t - 3.0 <= f <= t + 0.5]
            if before:
                hits += 1
                leads.append(t - min(before))
        flags_far += sum(
            1
            for f in c["flags"]
            if not any(t - 3.0 <= f <= t + 0.5 for t in c["incidents"])
        )
    rep = {"runs": len(runs), "minutes": round(minutes, 1),
           "speed_2s_error_px_median": round(float(np.median(speed)), 2) if speed else None,
           "stay_put_error_px_median": round(float(np.median(stay)), 2) if stay else None,
           "incidents": incidents, "still_signal_caught": hits, "still_signal_lead_s_median": round(float(np.median(leads)), 2) if leads else None,
           "still_signal_false_per_minute": round(flags_far / max(minutes, 1e-6), 2),
           "repeat_incidents_same_place_and_direction": repeats, "repeat_share": round(repeats / max(1, incidents), 3)}  # fmt: skip
    print(json.dumps(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
