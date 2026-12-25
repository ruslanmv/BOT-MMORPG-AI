"""The one final test on the 7 unseen tracks (docs/torcs-task.md). Refuses to run twice or with a changed driver.

python devtools/torcs/final.py freeze --net NET.txt     # copies the weights, writes the sha256 of driver + weights
python devtools/torcs/final.py run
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
OUT = ROOT / "docs" / "torcs-results"
NET, FROZEN = OUT / "driver-weights.txt", OUT / "frozen.json"
FILES = [T.HERE / "driver" / "botmmo.cpp", T.HERE / "driver" / "botmmo.xml", T.HERE / "torcs.py", Path(__file__).resolve(), NET]  # fmt: skip


def hashes() -> dict:
    return {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in FILES}  # fmt: skip


def verdict(ours: dict, untrained: dict, stock: dict) -> dict:
    """The rule from docs/torcs-task.md. Every argument: track -> result (stock: track -> driver -> result)."""

    def t(r):
        return r["time"] if r["why"] == "finished" else float("inf")

    tracks = T.SPLIT["final"]
    done = [x for x in tracks if ours[x]["why"] == "finished"]
    faster = [x for x in done if t(ours[x]) < t(untrained[x])]
    beaten = {x: sorted(d for d, r in stock[x].items() if x in done and t(ours[x]) < t(r)) for x in tracks}  # fmt: skip
    good = [x for x in tracks if len(beaten[x]) >= 3]
    ok = len(done) == 7 and len(faster) == 7 and len(good) >= 5
    return {"verdict": "PASS" if ok else "FAIL", "finished": len(done), "faster_than_untrained": len(faster),
            "tracks_beating_3_of_4": len(good), "beaten": beaten}  # fmt: skip


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "freeze":
        if (OUT / "final.json").exists():
            sys.exit("the final was already run")
        shutil.copy(sys.argv[sys.argv.index("--net") + 1], NET)
        FROZEN.write_text(json.dumps(hashes(), indent=1) + "\n")
        print(FROZEN.read_text())
        return 0
    if cmd != "run":
        sys.exit(__doc__)
    if (OUT / "final.json").exists():
        sys.exit("the final was already run; it runs once")
    if json.loads(FROZEN.read_text()) != hashes():
        sys.exit("driver or weights changed after the freeze")
    T.build()
    tracks = T.SPLIT["final"]
    jobs = [lambda b, x=x: b.ours(x, NET) for x in tracks]
    jobs += [lambda b, x=x: b.ours(x, None) for x in tracks]
    jobs += [lambda b, x=x, d=d: b.stock(x, d) for x in tracks for d in sorted(T.STOCK)]
    rs = T.many(jobs)
    ours, un = dict(zip(tracks, rs[:7])), dict(zip(tracks, rs[7:14]))
    stock: dict = {x: {} for x in tracks}
    for r in rs[14:]:
        stock[r["track"]][r["driver"]] = r
    v = verdict(ours, un, stock)
    (OUT / "final.json").write_text(json.dumps({**v, "ours": ours, "untrained": un, "stock": stock}, indent=1) + "\n")  # fmt: skip
    print(json.dumps(v, indent=1))
    for x in tracks:
        print(f"{x:12}", ours[x].get("time"), "before practice", un[x].get("time"),
              {d: r.get("time") for d, r in stock[x].items()})  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
