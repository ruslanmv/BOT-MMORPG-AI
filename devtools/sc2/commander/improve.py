"""Commander P5: get better than the teacher by expert iteration (docs/sc2-commander-design.md).

Each round:
  1. PLAY   the champion plays --games games vs the built-in AI (--difficulties, training maps only), sampling its
            choices (--temperature) so it tries other plans; decision logs + results go to <out>/round-K/play.
  2. LEARN  a candidate is fine-tuned from the champion on the WON games only (this round + earlier rounds + the
            imitation data's wins), so it repeats what worked.
  3. GATE   champion and candidate play the same fixed check games (greedy, --check-seeds, training maps); the
            candidate becomes champion only if it wins MORE of them (ties keep the champion).
Everything is saved per round (resumable); the final-test maps are refused. Runs on the Windows PC (32 cores, CUDA).

    SC2PATH=... .dev-data/sims/venv-sc2/bin/python devtools/sc2/commander/improve.py --start .dev-data/sc2/commander/v0-gpu \
        --data .dev-data/sc2/commander/s0-pc-1 .dev-data/sc2/commander/s0-sandbox --out E:/botmmo-models/sc2-commander/p5 \
        --rounds 4 --games 48 --difficulties Harder VeryHard --parallel 8
"""

from __future__ import annotations

import argparse
import itertools
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gen_data import FINAL_MAPS, RACES, TRAIN_MAPS  # noqa: E402


def play_jobs(maps, difficulties, n: int, seed: int) -> list:
    """n games spread over maps x races x difficulties, each with its own seed (pure; tested)."""
    combos = list(itertools.product(difficulties, maps, RACES))
    return [{"difficulty": d, "map": m, "race": r, "seed": seed + i} for i, (d, m, r) in
            zip(range(n), itertools.cycle(combos))]  # fmt: skip


def run_games(
    model: Path, jobs: list, out: Path, temperature: float, parallel: int
) -> list:
    out.mkdir(parents=True, exist_ok=True)

    def one(j):
        cmd = [sys.executable, str(HERE / "play.py"), "--map", j["map"], "--race", j["race"], "--difficulty", j["difficulty"],
               "--seed", str(j["seed"]), "--model", str(model), "--temperature", str(temperature), "--out", str(out)]  # fmt: skip
        r = subprocess.run(cmd, capture_output=True, text=True)
        line = next((x for x in r.stdout.splitlines() if x.startswith("{")), None)
        return json.loads(line) if line else {"error": "game failed", **j}

    with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
        return list(pool.map(one, jobs))


def wins(results: list) -> int:
    return sum(1 for r in results if r.get("won"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--start", required=True, help="the first champion (e.g. v0)")
    ap.add_argument(
        "--data",
        nargs="*",
        default=[],
        help="imitation data folders (their won games anchor the learning)",
    )
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--games", type=int, default=48)
    ap.add_argument("--difficulties", nargs="+", default=["Harder", "VeryHard"])
    ap.add_argument("--maps", nargs="+", default=list(TRAIN_MAPS))
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--check-seeds", type=int, default=9000)
    ap.add_argument("--check-games", type=int, default=18)
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--parallel", type=int, default=4)
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE.parents[1] / "windows_pc"))
    import gentle

    a.parallel = gentle.on_owner_pc("StarCraft II games", a.parallel, 3)
    bad = [m for m in a.maps if m in FINAL_MAPS]
    if bad:
        raise SystemExit(f"final-test maps are never used for training: {bad}")
    out = Path(a.out)
    log = out / "improve.jsonl"
    champion = out / "champion"
    if not champion.exists():
        shutil.copytree(a.start, champion)
    check = play_jobs(a.maps, a.difficulties, a.check_games, a.check_seeds)
    for k in range(1, a.rounds + 1):
        rd = out / f"round-{k}"
        if (rd / "done.json").exists():  # resumable
            continue
        played = run_games(
            champion,
            play_jobs(a.maps, a.difficulties, a.games, 100000 * k),
            rd / "play",
            a.temperature,
            a.parallel,
        )
        won_dirs = [str(out / f"round-{i}" / "play") for i in range(1, k + 1)] + list(
            a.data
        )
        subprocess.run([sys.executable, str(HERE / "train.py"), "--data", *won_dirs, "--only-won", "--init", str(champion),
                        "--epochs", str(a.epochs), "--out", str(rd / "candidate")], check=True)  # fmt: skip
        champ_check = run_games(champion, check, rd / "check-champion", 0.0, a.parallel)
        cand_check = run_games(
            rd / "candidate", check, rd / "check-candidate", 0.0, a.parallel
        )
        promoted = wins(cand_check) > wins(champ_check)
        if promoted:
            shutil.rmtree(champion)
            shutil.copytree(rd / "candidate", champion)
        row = {"round": k, "played": len(played), "played_wins": wins(played), "check_champion": wins(champ_check),
               "check_candidate": wins(cand_check), "check_games": len(check), "promoted": promoted}  # fmt: skip
        (rd / "done.json").write_text(json.dumps(row))
        with open(log, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
