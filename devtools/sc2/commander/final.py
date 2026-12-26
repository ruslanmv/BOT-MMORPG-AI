"""StarCraft II Commander L2 final test (docs/starcraft2-task.md "Commander L2"): run ONCE, after the rule is committed.

4 final maps (never used for training or design checks) x 3 races x {Harder, VeryHard} x 2 = 48 games, plus the
Skyfleet teacher on the same games for the honest comparison (reported, not part of the pass rule). Refuses to start
unless sha256(<model>/model.pth) starts with --frozen. Resumable: games already in games.jsonl are skipped.
  SC2PATH=... python devtools/sc2/commander/final.py --model <folder> --frozen <sha16> --out <folder> [--parallel 6]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gen_data import FINAL_MAPS, RACES  # noqa: E402

DIFFICULTIES = ("Harder", "VeryHard")
SEED0 = 9101  # final seeds 9101.. (never used before)


def games():
    out, s = [], SEED0
    for diff in DIFFICULTIES:
        for m in FINAL_MAPS:
            for race in RACES:
                for _ in range(2):
                    out.append({"map": m, "race": race, "difficulty": diff, "seed": s})
                    s += 1
    return out


def verdict(rows):
    res = {}
    for d in DIFFICULTIES:
        g = [r for r in rows if r["difficulty"] == d and r["who"] == "model"]
        t = [r for r in rows if r["difficulty"] == d and r["who"] == "teacher"]
        res[d] = {"model": f"{sum(r['won'] for r in g)}/{len(g)}", "teacher": f"{sum(r['won'] for r in t)}/{len(t)}",
                  "pass": len(g) == 24 and sum(r["won"] for r in g) / 24 >= 0.70}  # fmt: skip
    res["verdict"] = "PASS" if all(res[d]["pass"] for d in DIFFICULTIES) else "FAIL"
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument(
        "--frozen", required=True, help="sha256 prefix of model.pth written in the rule"
    )
    ap.add_argument("--out", required=True)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--no-teacher", action="store_true")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE.parents[1] / "windows_pc"))
    import gentle

    model = Path(a.model).resolve()
    sha = hashlib.sha256((model / "model.pth").read_bytes()).hexdigest()
    if len(a.frozen) < 12 or not sha.startswith(a.frozen):
        raise SystemExit(
            f"refused: model sha256 {sha[:16]} is not the frozen {a.frozen}"
        )
    a.parallel = gentle.on_owner_pc("StarCraft II games", a.parallel, 3)
    # absolute: games run with cwd=out, so a relative path would nest out/out (PC, 2026-12-24)
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    log = out / "final.jsonl"
    done = (
        {(r["seed"], r["who"]) for r in map(json.loads, log.open())}
        if log.exists()
        else set()
    )
    todo = [
        (g, w)
        for g in games()
        for w in (("model",) if a.no_teacher else ("model", "teacher"))
        if (g["seed"], w) not in done
    ]

    def run(item):
        g, who = item
        cmd = [sys.executable, str(HERE / "play.py"), "--map", g["map"], "--race", g["race"], "--difficulty", g["difficulty"],
               "--seed", str(g["seed"]), "--out", str(out / f"{who}-{g['seed']}")] + (["--model", str(model)] if who == "model" else [])  # fmt: skip
        p = subprocess.run(cmd, capture_output=True, text=True, cwd=str(out))
        line = next((x for x in p.stdout.splitlines() if x.startswith('{"map')), None)
        r = (
            json.loads(line)
            if line
            else {"won": False, "error": (p.stderr or "")[-300:]}
        )
        row = {**g, "who": who, "won": bool(r.get("won")), "game_seconds": r.get("game_seconds"), "model_sha256": sha if who == "model" else None, **({"error": r["error"]} if "error" in r else {})}  # fmt: skip
        with log.open("a") as f:
            f.write(json.dumps(row) + "\n")
        return row

    with ThreadPoolExecutor(max(1, a.parallel)) as ex:
        list(ex.map(run, todo))
    rows = [json.loads(x) for x in log.open()]
    res = verdict(rows)
    (out / "verdict.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
