"""Check and train on recordings of the player's OWN play (made in the app: "I'm the teacher"), development only.

  python devtools/own_play/own_play.py check --data <app data>/premium --game "Genshin walk"
  python devtools/own_play/own_play.py train --data <app data>/premium --game "Genshin walk"

check: is every recording of that name usable? Pictures not black, the game really moving, keys and camera saved,
       enough minutes. Run it after the first minute, before anybody plays for half an hour for nothing.
train: one AI from all recordings of that name, on this PC gently (devtools/windows_pc/gentle.py), then the trainer's
       own test on parts of the play it never saw. The result says how well it predicts the player's next move from the
       picture. That is NOT the same as playing.

It reads files only. It never opens a game, never looks at the screen and never presses a key.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "devtools" / "windows_pc"))

PER_MINUTE = 600  # the app saves 10 pictures a second
ENOUGH_MIN = (
    25.0  # minutes of play over all recordings before training is worth the electricity
)


def find(data: Path, game: str) -> list:
    """The recordings made under exactly this name, oldest first."""
    out = []
    for man in sorted((data / "datasets").glob("me-*/manifest.json")):
        m = json.loads(man.read_text(encoding="utf-8"))
        if str(m.get("game", "")).strip().lower() == game.strip().lower():
            out.append((man.parent.name, m))
    return sorted(out, key=lambda x: float(x[1].get("created_at", 0)))


def useful(active, cursor):
    """Which pictures teach something: the player did something within 2 s, and no menu or map was open within 1 s.
    A game that always shows the mouse cursor has no such sign for menus, so there only the first rule counts."""
    import numpy as np

    def near(x, n):
        return np.convolve(x.astype(int), np.ones(2 * n + 1, int))[n:-n] > 0

    keep = near(active, 20)
    return keep if cursor.mean() > 0.8 else keep & ~near(cursor > 0, 10)


def look(data: Path, dataset_id: str) -> dict:
    """Numbers that show whether one recording is usable, and what is wrong in plain words."""
    import numpy as np

    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.ai_training import mmorpg_trainer as t

    root = data / "datasets"
    m = ds.load_manifest(root, dataset_id)
    names = t.mmorpg_schema(root, dataset_id)["actions"]
    items = [(dataset_id, e["episode_id"]) for e in m["episodes"]]
    bright, still, pictures = [], 0, 0
    for k in range(
        0, len(items), max(1, len(items) // 12)
    ):  # a sample is enough and keeps memory small
        fr = t.load_many(root, [items[k]]).frames[::5].astype(np.int16)
        bright += list(fr.mean((1, 2, 3)))
        still += int((np.abs(np.diff(fr, axis=0)).mean((1, 2, 3)) < 0.3).sum())
        pictures += max(0, len(fr) - 1)
    arr = t.load_many(root, items, frames=False)
    pressed = {
        n: int(c)
        for n, c in zip(names, (arr.actions | (arr.presses > 0)).sum(0))
        if c and n != "idle"
    }
    turning = (np.abs(arr.mouse[:, 2:4] - 0.5) > 0.002).any(1)
    turned = float(turning.mean())
    played = (arr.actions[:, [n != "idle" for n in names]] > 0).any(1) | (arr.presses.sum(1) > 0)  # fmt: skip
    use = useful(played | turning, arr.cursor)
    dark = float((np.asarray(bright) < 4).mean())
    r = {
        "id": dataset_id,
        "minutes": round(len(arr.mouse) / PER_MINUTE, 1),
        "useful_minutes": round(float(use.sum()) / PER_MINUTE, 1),
        "black_pictures": round(dark, 2),
        "still_pictures": round(still / max(1, pictures), 2),
        "camera_moving": round(turned, 2),
        "any_key": round(
            float(arr.actions[:, [n != "idle" for n in names]].any(1).mean()), 2
        ),
        "keys": dict(sorted(pressed.items(), key=lambda kv: -kv[1])[:12]),
    }
    wrong = []
    if dark > 0.05:
        wrong.append(
            "many pictures are black: play in a borderless window, not exclusive fullscreen"
        )
    if r["still_pictures"] > 0.5:
        wrong.append("the picture hardly changes: was this a menu or a paused game?")
    if r["any_key"] < 0.2:
        wrong.append("almost no keys were saved: start the app as administrator")
    if turned < 0.02:
        wrong.append(
            "the camera never turned: play with the mouse, not with a controller"
        )
    r["problems"] = wrong
    r["notes"] = []
    if use.mean() < 0.75:
        r["notes"].append(
            f"{round(100 * (1 - float(use.mean())))}% of it is standing still or menus and does not count"
        )
    return r


def clean_copy(data: Path, dataset_id: str) -> tuple:
    """A copy of one recording in which menus and standing still are marked "do not learn from this".
    The player's own recording is never changed. Returns (folder of the copies, share of the pictures kept)."""
    import shutil

    import numpy as np

    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.ai_training import mmorpg_trainer as t

    src, root = data / "datasets", data / "own_play_clean"
    m = ds.load_manifest(src, dataset_id)
    names = t.mmorpg_schema(src, dataset_id)["actions"]
    items = [(dataset_id, e["episode_id"]) for e in m["episodes"]]
    out = root / ds.safe_id(dataset_id, "dataset_id")
    if out.exists():
        shutil.rmtree(out)  # our own earlier copy
    shutil.copytree(src / dataset_id, out)
    # over the whole recording, not block by block: standing still often starts in one block and ends in the next
    all_masks = [ds.load_episode(src, dataset_id, e)[2] for e in m["episodes"]]
    arr = t.load_many(src, items, frames=False)
    turning = (np.abs(arr.mouse[:, 2:4] - 0.5) > 0.002).any(1)
    played = (arr.actions[:, [n != "idle" for n in names]] > 0).any(1) | (arr.presses.sum(1) > 0)  # fmt: skip
    use, at, kept, total = useful(played | turning, arr.cursor), 0, 0, 0
    for e, mask in zip(m["episodes"], all_masks):
        mask = np.asarray(mask, bool).copy()
        n = int(mask.sum())
        mask[np.flatnonzero(mask)] = use[at : at + n]
        at, kept, total = at + n, kept + int(mask.sum()), total + len(mask)
        path = out / e["file"]
        with np.load(path, allow_pickle=False) as z:
            data_ = {k: z[k] for k in z.files}
        np.savez_compressed(path, **{**data_, "label_mask": mask})
        e["sha256"] = ds._sha256(path)
    (out / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    return root, kept / max(1, total)


def check(data: Path, game: str) -> dict:
    rows = [look(data, d) for d, _ in find(data, game)]
    good = [r for r in rows if not r["problems"]]
    minutes = round(sum(r["useful_minutes"] for r in good), 1)
    return {
        "game": game,
        "recordings": rows,
        "good_minutes": minutes,
        "ready_to_train": minutes >= ENOUGH_MIN and len(good) >= 3,
        "still_needed_minutes": round(max(0.0, ENOUGH_MIN - minutes), 1),
        "good_ids": [r["id"] for r in good],
    }


def train(data: Path, game: str, epochs: int) -> dict:
    import gentle

    c = check(data, game)
    if not c["ready_to_train"]:
        raise SystemExit(json.dumps({"not_ready": c}, indent=1))
    gentle.begin(f"training on own play ({game})")
    from bot_mmorpg.plugins.ai_training import mmorpg_trainer as t

    seen, breath = {"n": 0}, gentle.Breather()

    def breathe() -> bool:  # the trainer asks this between steps: use it to stay cool
        seen["n"] += 1
        breath()
        if seen["n"] % 200 == 0:
            why = gentle.unsafe(*gentle.power())
            if why:
                print(why, file=sys.stderr, flush=True)
                return True
            gentle.rest()
        return False

    ids = c["good_ids"]
    for i in ids:
        root, _ = clean_copy(data, i)
    res = t.train(root, ids[-1], more_datasets=ids[:-1], epochs=epochs, should_stop=breathe,
                  on_progress=lambda info: print(json.dumps(info, default=str), flush=True))  # fmt: skip
    out = data / "mmorpg_runs" / f"{ids[-1]}-{time.strftime('%Y%m%d-%H%M%S')}"
    if res["gate"]["accepted"]:
        t.export_candidate(
            res, root, ids[-1], game, out, None
        )  # stays on this PC, never registered
    else:
        out.mkdir(parents=True)
    report = {k: v for k, v in res.items() if k != "model"}
    (out / "own_play_report.json").write_text(
        json.dumps(report, indent=1, default=str), encoding="utf-8"
    )
    return {
        "passed": res["gate"]["accepted"],
        "gate": res["gate"],
        "test": res["test"],
        "folder": str(out),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["check", "train"])
    ap.add_argument(
        "--data", required=True, help="the app's premium folder (holds datasets/me-...)"
    )
    ap.add_argument(
        "--game",
        required=True,
        help="the name you gave the game in the app, one name per lesson",
    )
    ap.add_argument("--epochs", type=int, default=15)
    a = ap.parse_args(argv)
    r = (
        check(Path(a.data), a.game)
        if a.what == "check"
        else train(Path(a.data), a.game, a.epochs)
    )
    print(json.dumps(r, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
