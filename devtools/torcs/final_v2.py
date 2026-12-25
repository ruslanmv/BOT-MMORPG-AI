"""The one final test of TORCS driver v2 (rule in docs/torcs-task.md). Refuses to run twice or with changed files.

python devtools/torcs/final_v2.py freeze --net NET.txt     # copies the weights, writes the sha256 of everything used
python devtools/torcs/final_v2.py run                      # makes the 20 new tracks (seeds from 9001) and races
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torcs as T

ROOT = T.HERE.parents[1]
OUT = ROOT / "docs" / "torcs-results" / "v2"
NET, FROZEN, FINAL = OUT / "driver-weights.txt", OUT / "frozen.json", OUT / "final.json"
FILES = [T.HERE / "driver" / "botmmo.cpp", T.HERE / "driver" / "botmmo.xml", T.HERE / "torcs.py", T.HERE / "tracks.py", Path(__file__).resolve(), NET]  # fmt: skip
FIRST_SEED, NEW = 9001, 20
MUST_FINISH = ("bt", "berniw", "inferno")


def hashes() -> dict:
    return {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in FILES}  # fmt: skip


def t(r: dict) -> float:
    return r["time"] if r["why"] == "finished" else float("inf")


def verdict(ours: dict, untrained: dict, stock: dict, new: list) -> dict:
    """The v2 rule. Every argument: track -> result (stock: track -> driver -> result); new: the 20 generated tracks."""
    game = T.SPLIT["final"]
    tracks = [*game, *new]
    if len(new) != NEW or len(game) != 7:
        raise ValueError("the final needs 7 game tracks and 20 new ones")
    done = [x for x in tracks if ours[x]["why"] == "finished"]
    faster = [x for x in done if t(ours[x]) < t(untrained[x])]
    beaten = {x: sorted(d for d, r in stock[x].items() if x in done and t(ours[x]) < t(r)) for x in tracks}  # fmt: skip
    good_game = sum(len(beaten[x]) >= 3 for x in game)
    good_new = sum(len(beaten[x]) >= 3 for x in new)
    ok = len(done) == 27 and len(faster) == 27 and good_game >= 5 and good_new >= 14
    return {"verdict": "PASS" if ok else "FAIL", "tracks": 27, "finished": len(done), "faster_than_untrained": len(faster),
            "not_faster": [x for x in tracks if x not in faster], "game_tracks_beating_3_of_4": good_game,
            "new_tracks_beating_3_of_4": good_new, "beaten": beaten}  # fmt: skip


def new_tracks() -> tuple:
    """The first 20 generated tracks from seed 9001 up that bt, berniw and inferno can all finish, and their times."""
    import tracks as G

    names, stock, seed = [], {}, FIRST_SEED
    while len(names) < NEW:
        batch = [G.write(s, T.GEN) for s in range(seed, seed + 8)]

        seed += 8
        rs = T.many([lambda b, x=x, d=d: b.stock(x, d) for x in batch for d in sorted(T.STOCK)])  # fmt: skip
        for x in batch:
            mine = {r["driver"]: r for r in rs if r["track"] == x}
            if len(names) < NEW and all(mine[d]["why"] == "finished" for d in MUST_FINISH):  # fmt: skip
                names.append(x)
                stock[x] = mine
    return names, stock


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "freeze":
        if FINAL.exists():
            sys.exit("the final was already run")
        OUT.mkdir(parents=True, exist_ok=True)
        shutil.copy(sys.argv[sys.argv.index("--net") + 1], NET)
        FROZEN.write_text(json.dumps(hashes(), indent=1) + "\n")
        print(FROZEN.read_text())
        return 0
    if cmd != "run":
        sys.exit(__doc__)
    if FINAL.exists():
        sys.exit("the final was already run; it runs once")
    if json.loads(FROZEN.read_text()) != hashes():
        sys.exit("driver, weights or rule changed after the freeze")
    T.build()
    new, stock = new_tracks()
    game = T.SPLIT["final"]
    for r in T.many([lambda b, x=x, d=d: b.stock(x, d) for x in game for d in sorted(T.STOCK)]):  # fmt: skip
        stock.setdefault(r["track"], {})[r["driver"]] = r
    tracks = [*game, *new]
    rs = T.many([lambda b, x=x, n=n: b.ours(x, n) for n in (NET, None) for x in tracks])
    ours, un = dict(zip(tracks, rs[:27])), dict(zip(tracks, rs[27:]))
    v = verdict(ours, un, stock, new)
    FINAL.write_text(json.dumps({**v, "new_tracks": new, "ours": ours, "untrained": un, "stock": stock}, indent=1) + "\n")  # fmt: skip
    print(json.dumps({k: x for k, x in v.items() if k != "beaten"}, indent=1))
    for x in tracks:
        print(f"{x:14}", ours[x].get("time"), "before practice", un[x].get("time"),
              {d: r.get("time") for d, r in stock[x].items()})  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
