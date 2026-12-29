"""Learn "is this way open?" from the PC's own walks (tries.py). GENSHIN_RULE.md is the rule; this file carries it out. Runs on the PC; pictures stay there.

    python devtools/outdoor_obstacles/genshin_train.py plan  --runs .dev-data/genshin_map      # counts, which areas are for the test; decided once
    python devtools/outdoor_obstacles/genshin_train.py sheet                                    # 100 training pictures to look at, never test pictures
    python devtools/outdoor_obstacles/genshin_train.py train --labels-right 96 [--start luanti.pt]
    python devtools/outdoor_obstacles/genshin_train.py test                                     # once; a pass switches the advice on

Everything is kept in .dev-data/outdoor_obstacles. ``plan`` looks at the labels' numbers only, never at a picture, and does not change afterwards:
runs recorded later in a test area stay out of the training, later runs elsewhere are added to it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402
import way_eyes as we  # noqa: E402

HOME = HERE.parents[1] / ".dev-data" / "outdoor_obstacles"
NEED = {"pictures": 3000, "not_open": 750, "areas": 4}
TEST_NOT_OPEN, TEST_AREAS, TEST_SHARE = 100, 2, 0.35
FOUND, FALSE, AIM, LABELS_RIGHT = 0.60, 0.10, 0.06, 90
GO = 0.65  # found on the unseen thirds of the training; with less the one test is not spent, more is recorded
FOLDS, WIDE = 3, 320


def runs(root, areas: dict | None = None) -> list:
    """Every labelled picture with its run and area. A run without a known area is an area of its own name: better one too many than two mixed."""
    rows = []
    for f in sorted(Path(root).rglob("tries.jsonl")):
        folder = f.parent
        run = folder.parent.name if folder.name == "tries" else folder.name
        for r in check.read([folder]):
            area = r["place"].rsplit(":", 1)[0]
            if areas and run in areas:
                area = f"area{areas[run]}"
            rows.append(r | {"run": run, "area": area})
    return rows


def plan(rows) -> dict:
    """Which areas are the test: in the order of their names' sha256, until there is enough. Never more than a third of the pictures if it can be helped."""
    n = defaultdict(Counter)
    for r in rows:
        n[r["area"]]["all"] += 1
        n[r["area"]]["not_open"] += r["label"] != "open"
    have = {"pictures": len(rows), "not_open": sum(c["not_open"] for c in n.values()), "areas": len(n)}  # fmt: skip
    test: list = []
    for a in sorted(n, key=lambda a: hashlib.sha256(a.encode()).hexdigest()):
        if len(test) >= TEST_AREAS and sum(n[t]["not_open"] for t in test) >= TEST_NOT_OPEN:  # fmt: skip
            break
        if sum(n[t]["all"] for t in [*test, a]) <= TEST_SHARE * len(rows) or not test:
            test.append(a)
    enough = {"test areas": len(test) >= TEST_AREAS, "test not open": sum(n[t]["not_open"] for t in test) >= TEST_NOT_OPEN,
              "training areas": len(n) - len(test) >= 2} | {k: have[k] >= v for k, v in NEED.items()}  # fmt: skip
    return {"have": have, "areas": {a: dict(c) for a, c in n.items()}, "test": sorted(test), "enough": enough, "ready": all(enough.values())}  # fmt: skip


def load(rows, wide: int = WIDE):
    high = wide * 9 // 16
    x = np.zeros((len(rows), 3, high, wide), np.uint8)
    for i, r in enumerate(rows):
        im = cv2.resize(cv2.imread(r["path"]), (wide, high), interpolation=cv2.INTER_AREA)  # fmt: skip
        x[i] = im[..., ::-1].transpose(2, 0, 1)
    way = np.array([we.WAYS.index(r["rel"]) for r in rows])
    shut = np.array([r["label"] != "open" for r in rows], np.float32)
    return torch.from_numpy(x), torch.from_numpy(way), torch.from_numpy(shut)


def folds(rows, k: int = FOLDS) -> np.ndarray:
    """Whole areas when there are enough of them, else whole runs: neighbouring pictures are nearly the same picture."""
    key = "area" if len({r["area"] for r in rows}) >= k else "run"
    size = Counter(r[key] for r in rows)
    load_, where = [0] * k, {}
    for g, n in sorted(size.items(), key=lambda v: (-v[1], v[0])):
        i = int(np.argmin(load_))
        where[g], load_[i] = i, load_[i] + n
    return np.array([where[r[key]] for r in rows])


def fit(x, way, shut, start, seed: int, epochs: int, device: str, lr: float = 2e-3, batch: int = 32):  # fmt: skip
    torch.manual_seed(seed)
    g = torch.Generator().manual_seed(seed)
    m = we.WayEyes(pretrained=start is None, wide=x.shape[3])
    if start is not None:
        m.load_state_dict(start)
    m.to(device)
    steps = max(1, len(x) // batch)
    opt = torch.optim.AdamW([{"params": m.body.parameters(), "lr": lr / 5}, {"params": m.head.parameters(), "lr": lr}], weight_decay=0.02)  # fmt: skip
    turn = torch.optim.lr_scheduler.OneCycleLR(opt, [lr / 5, lr], total_steps=epochs * steps)  # fmt: skip
    heavy = float((shut == 0).sum() / max(1, shut.sum()))
    for _ in range(epochs):
        m.train()
        order = torch.randperm(len(x), generator=g)
        for i in range(steps):
            k = order[i * batch : (i + 1) * batch]
            if len(k) < 2:
                continue
            xx, ww = we.varied(x[k], way[k], g)
            s = m(xx.to(device))[torch.arange(len(k)), ww]
            y = shut[k] * 0.9 + 0.05
            w = 1 + shut[k] * (heavy - 1)
            loss = nn.functional.binary_cross_entropy_with_logits(s, y.to(device), weight=w.to(device))  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
            turn.step()
    return m.cpu().eval()


def train(rows, out: Path, start_file=None, epochs: int = 14, seed: int = 0) -> dict:
    """Three networks, each without one third of the areas. The limit comes from what each says about the third it never saw."""
    device = "cuda" if torch.cuda.is_available() else "cpu"
    start = None if start_file is None else we.load(start_file)[0][-1]
    wide = WIDE if start is None else start.wide
    x, way, shut = load(rows, wide)
    f, unseen, states = folds(rows), np.zeros(len(rows)), []
    for i in range(FOLDS):
        t, a, b = time.time(), torch.from_numpy(f != i), torch.from_numpy(f == i)
        m = fit(x[a], way[a], shut[a], None if start is None else start.state_dict(), seed + i, epochs, device)  # fmt: skip
        unseen[f == i] = we.together([m], x[b], way[b])
        states.append({"state": m.state_dict(), "settings": {"wide": wide}})
        print(json.dumps({"part": i, **we.numbers(unseen[f == i], shut[b].numpy(), 0.5), "seconds": round(time.time() - t)}), flush=True)  # fmt: skip
    s = shut.numpy()
    limit = we.limit_for(unseen, s, AIM)
    blind = [float(shut[way == k].mean()) if (way == k).any() else 0.0 for k in range(len(we.WAYS))]  # fmt: skip
    n = we.numbers(unseen, s, limit)
    torch.save({"joined": states, "limit": limit, "choose": n, "blind": blind}, out)
    return {"limit": round(limit, 3), **n, "good enough for the test": n["not_open_found"] >= GO, "device": device, "started_from": "Luanti" if start_file else "ImageNet"}  # fmt: skip


def sheet(rows, out) -> None:
    """Ten in a row, numbered, with an arrow where she walked and the label: easy to count the wrong ones."""
    tiles = []
    for i, r in enumerate(rows):
        im, c = cv2.resize(cv2.imread(r["path"]), (224, 128)), check.COLOUR[r["label"]]
        cv2.arrowedLine(im, (112, 118), (112 + int(np.sign(r["rel"])) * 50, 60), c, 3, tipLength=0.3)  # fmt: skip
        cv2.rectangle(im, (0, 0), (110, 20), (0, 0, 0), -1)
        cv2.putText(im, f"{i + 1} {r['label']}", (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 1)  # fmt: skip
        tiles.append(im)
    tiles += [np.zeros((128, 224, 3), np.uint8)] * (-len(tiles) % 10)
    cv2.imwrite(str(out), np.vstack([np.hstack(tiles[i : i + 10]) for i in range(0, len(tiles), 10)]))  # fmt: skip


def verdict(p, rows, shut, way, limit: float, blind) -> dict:
    n, exact = we.numbers(p, shut, limit), we.numbers(p, shut, limit, digits=15)
    areas = np.array([r["area"] for r in rows])
    rules = {f"not open found >= {FOUND}": exact["not_open_found"] is not None and exact["not_open_found"] >= FOUND,
             f"open called not open <= {FALSE}": exact["open_called_not_open"] is not None and exact["open_called_not_open"] <= FALSE,
             "more right than always open": exact["right"] > exact["always_open_right"]}  # fmt: skip
    counts = n["not_open"] >= TEST_NOT_OPEN and len(set(areas)) >= TEST_AREAS
    return {"all": n, "auc_without_the_picture": we.numbers(np.array(blind)[way], shut, 1.0)["auc"], "limit": limit, "rules": rules, "counts": counts,
            "pass": all(rules.values()) and counts, "areas": we.split(p, shut, limit, areas), "labels": we.split(p, shut, limit, np.array([r["label"] for r in rows]))}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("plan", "sheet", "train", "test"))
    ap.add_argument("--runs", help="folder with the explorer's runs")
    ap.add_argument("--home", type=Path, default=HOME)
    ap.add_argument("--start", help="weights to go on from, e.g. the Luanti network")
    ap.add_argument("--labels-right", type=int, help="how many of the 100 pictures on the sheet carry the right label")  # fmt: skip
    ap.add_argument("--epochs", type=int, default=14)
    a = ap.parse_args(argv)
    home = a.home
    home.mkdir(parents=True, exist_ok=True)
    split, weights, result = home / "split.json", home / "genshin_way_eyes.pt", home / "genshin_test.json"  # fmt: skip
    kept = json.loads(split.read_text()) if split.exists() else None
    root = a.runs or (kept or {}).get("runs")
    if not root:
        raise SystemExit("plan --runs FOLDER first")
    known = home / "areas.json"
    rows = runs(root, json.loads(known.read_text()) if known.exists() else None)
    if a.what == "plan":
        p = plan(rows)
        if kept:
            p["test"], p["note"] = kept["test"], "the test areas were decided before and stay"  # fmt: skip
        elif p["ready"]:
            split.write_text(json.dumps({"runs": str(root), "test": p["test"], "decided": time.strftime("%Y-%m-%d %H:%M")}))  # fmt: skip
        print(json.dumps(p, indent=1))
        return 0 if p["ready"] or kept else 1
    if not kept:
        raise SystemExit("not enough pictures yet, or plan was not run")
    if result.exists():
        raise SystemExit(f"{result} is there: the test was played, nothing is trained or tested again under this rule")  # fmt: skip
    test_areas = set(kept["test"])
    if a.what == "test":
        rows = [r for r in rows if r["area"] in test_areas]
        unseen = torch.load(weights, map_location="cpu", weights_only=True)["choose"]["not_open_found"]  # fmt: skip
        if unseen < GO:
            raise SystemExit(f"only {unseen:.0%} found on the unseen thirds of the training, {GO:.0%} needed: record more, train again")  # fmt: skip
        models, limit, blind = we.load(weights)
        x, way, shut = load(rows, max(m.wide for m in models))
        sha = hashlib.sha256(weights.read_bytes()).hexdigest()
        r = verdict(we.together(models, x, way), rows, shut.numpy(), way.numpy(), limit, blind) | {"sha256": sha}  # fmt: skip
        result.write_text(json.dumps(r, indent=1))
        if r["pass"]:
            (home / "passed.json").write_text(json.dumps({"pass": True, "sha256": sha}))
        print(json.dumps({k: r[k] for k in ("all", "auc_without_the_picture", "rules", "counts", "pass", "areas")}, indent=1))  # fmt: skip
        return 0
    rows = [r for r in rows if r["area"] not in test_areas]
    if a.what == "sheet":
        g = np.random.default_rng(1)
        shut = [r for r in rows if r["label"] != "open"]
        op = [r for r in rows if r["label"] == "open"]
        some = [*(shut[i] for i in g.permutation(len(shut))[:50]), *(op[i] for i in g.permutation(len(op))[:50])]  # fmt: skip
        sheet(some, home / "sheet.jpg")
        print(home / "sheet.jpg", "training areas only:", len(shut), "not open,", len(op), "open")  # fmt: skip
        return 0
    if a.labels_right is None or a.labels_right < LABELS_RIGHT:
        raise SystemExit(f"look at the sheet first: at least {LABELS_RIGHT} of 100 labels must be right (--labels-right N)")  # fmt: skip
    print(json.dumps(train(rows, weights, a.start, a.epochs), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
