"""Train the small walking network that passed in Veloren on the player's own recordings (development only).

  python devtools/own_play/walk_net.py --data <app data>/premium --game "<lesson name>" --out <folder>

The same network and settings as devtools/veloren/picture_lesson.py (docs/veloren-picture-walk-task.md): picture now and
half a second ago in; hold W, jump, turn the mouse out. A person moves the mouse in short bursts, so the network learns
the average turn of the next half second. Every recording is cut into ten pieces; two of them are never learned from.

What the numbers mean: how well it predicts the player's camera on pieces it did not see, next to never turning. They do
not show that it can walk. It presses no key and is never published.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "veloren"), str(HERE.parent / "windows_pc"),
                str(HERE.parents[1] / "src")]  # fmt: skip
AHEAD, EDGE, PIECES = (
    5,
    30,
    10,
)  # pictures: half a second; 3 s dropped at each end of a piece


def next_turn(dx):
    """The average mouse turn of this picture and the four after it."""
    import numpy as np

    padded = np.concatenate([dx, np.zeros(AHEAD - 1, dx.dtype)])
    return np.convolve(padded, np.ones(AHEAD) / AHEAD, "valid")


def pieces(n: int) -> list:
    """(first, last) of ten pieces with a gap between neighbours, so a test piece does not look like its neighbour."""
    cut = [round(k * n / PIECES) for k in range(PIECES + 1)]
    return [(a + EDGE // 2, b - EDGE // 2) for a, b in zip(cut, cut[1:])]


def prepare(data: Path, ids: list, out: Path) -> tuple:
    """Pictures and labels of the useful moments as training files. Returns (files, turn scale, facts)."""
    import numpy as np
    import own_play
    import picture_lesson as le

    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.ai_training import mmorpg_trainer as t

    out.mkdir(parents=True, exist_ok=True)
    loaded = []
    for i in ids:
        root, _ = own_play.clean_copy(data, i)
        items = [(i, e["episode_id"]) for e in ds.load_manifest(root, i)["episodes"]]
        arr = t.load_many(root, items)
        names = t.mmorpg_schema(root, i)["actions"]
        loaded.append((arr, names.index("W"), names.index("Space")))
    turns = np.concatenate([np.abs(next_turn(a.mouse[:, 2] - 0.5)) for a, _, _ in loaded])  # fmt: skip
    scale = float(max(np.percentile(turns, 99), 1e-3))
    files, still = [], []
    for k, (arr, w, jump) in enumerate(loaded):
        turn = np.clip(next_turn(arr.mouse[:, 2] - 0.5) / scale, -1, 1)
        for p, (a, b) in enumerate(pieces(len(turn))):
            if b - a < 20:
                raise ValueError("a recording is too short for this")
            keep = [(arr.frames[j], j - a, bool(arr.actions[j, w]), bool(arr.actions[j, jump]), float(turn[j]))
                    for j in range(a, b)]  # fmt: skip
            f = out / f"rec{k:02}-{p}.npz"
            le.save_run(f, keep)
            files.append(f)
            if p % 5 == 4:
                still.append(np.abs(turn[a:b]))
    return files, scale, {"turn_error_never_turning": round(float(np.concatenate(still).mean()), 3)}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=12)
    a = ap.parse_args(argv)
    import gentle
    import own_play
    import picture_lesson as le

    ids = own_play.check(Path(a.data), a.game)["good_ids"]
    if not ids:
        raise SystemExit("no good recording of this lesson yet")
    out = Path(a.out)
    gentle.begin("the walking network on the player's recordings")
    files, scale, facts = prepare(Path(a.data), ids, out / "pieces")
    res = le.train(files, out / "walker.pt", a.epochs)
    report = {"recordings": len(ids), "pictures": res["pictures"], "turn_scale": scale, **res["last"], **facts,
              "looks_better_than_never_turning": res["last"]["turn_error"] < facts["turn_error_never_turning"]}  # fmt: skip
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
