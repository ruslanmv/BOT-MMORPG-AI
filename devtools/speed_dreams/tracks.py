"""Which Speed Dreams tracks are for practice, for checking and for the one final test (docs/speed-dreams-task.md).

The choice is a fixed rule about the track's NAME, made on 2027-01-01 before any training:
- only asphalt circuits and roads that two of the game's three drivers (simplix, dandroid, shadow) can finish alone;
- a track that also exists in TORCS is never a final track, because our driver comes from there;
- of the others, by sha256("speed-dreams-2027:" + name) % 5: 0 and 1 final, 2 check, the rest practice.

    python devtools/speed_dreams/tracks.py time      # the game's own drivers on every track, saved once
    python devtools/speed_dreams/tracks.py           # the split
"""

from __future__ import annotations

import hashlib
import json
import importlib.util
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sd

TIMES = Path(__file__).resolve().parents[2] / "docs/speed-dreams-results/game-drivers.json"
GAME_DRIVERS = {"simplix_sc": 0, "dandroid_sc": 0, "shadow_sc": 1}  # all in the same car as ours
IN_TORCS = {"aalborg", "brondehach", "corkscrew", "e-track-4", "forza", "ole-road-1", "ruudskogen", "spring", "street-1"}


def times() -> dict:
    """track -> driver -> seconds for 3 laps alone, or None."""
    return json.loads(TIMES.read_text()) if TIMES.exists() else {}


def part(name: str) -> str:
    n = int(hashlib.sha256(f"speed-dreams-2027:{name}".encode()).hexdigest(), 16) % 5
    if name in IN_TORCS:
        return "check" if n == 2 else "practice"
    return "final" if n < 2 else "check" if n == 2 else "practice"


def generate(seeds) -> list:
    """Random closed roads (the generator made for TORCS, same file format) as road/gen-SEED."""
    spec = importlib.util.spec_from_file_location("torcs_tracks", Path(__file__).resolve().parents[1] / "torcs/tracks.py")
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    with tempfile.TemporaryDirectory() as t:  # the generator expects TORCS's own folders around it
        folder = Path(t) / "share/tracks/road"
        folder.mkdir(parents=True)
        for s in seeds:
            goal = sd.SHARE / "tracks/road" / f"gen-{s}"
            if not (goal / f"gen-{s}.xml").exists():
                made.write(s, folder)
                shutil.copytree(folder / f"gen-{s}", goal, dirs_exist_ok=True)
    return [f"road/gen-{s}" for s in seeds]


def split() -> dict:
    out: dict = {"practice": [], "check": [], "final": []}
    for track, t in sorted(times().items()):
        if sum(v is not None for v in t.values()) >= 2:
            out[part(track.split("/")[1])].append(track)
    return out


def time_all() -> None:
    have = times()
    names = [f"{c}/{p.name}" for c in ("circuit", "road") for p in sorted((sd.SHARE / "tracks" / c).iterdir()) if p.is_dir() and not p.name.startswith("gen-")]
    todo = [(n, d, i) for n in names if n not in have for d, i in GAME_DRIVERS.items()]
    got = sd.many([lambda b, n=n, d=d, i=i: b.stock(n.split("/")[1], n.split("/")[0], d, i) for n, d, i in todo])
    for (n, d, _), r in zip(todo, got):
        have.setdefault(n, {})[d] = r["time"] if r["why"] == "finished" else None
    TIMES.parent.mkdir(parents=True, exist_ok=True)
    TIMES.write_text(json.dumps(have, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["time"]:
        time_all()
    for k, v in split().items():
        print(k, len(v), " ".join(v))
    print("not used:", [n for n, t in times().items() if sum(v is not None for v in t.values()) < 2])
