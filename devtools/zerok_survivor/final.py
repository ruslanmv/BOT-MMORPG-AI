"""The one final test (rule: docs/zerok-survivor-task.md, written 2026-12-26). Freeze first, commit, then run once.

python -I final.py freeze --numbers results/hunters.json          # writes results/frozen.json; commit it before "run"
python -I final.py run --engine DIR --data DIR --out DIR          # seeds 5001-5010, ours and CAI; continues after a stop
python -I final.py verdict --out DIR                              # writes results/final.json
"""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from play import GAME, MAP, play  # noqa: E402

SEEDS, MINUTES, LEVEL, NEEDED = range(5001, 5011), 30, "Normal", 6
FROZEN = HERE / "results" / "frozen.json"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("what", choices=("freeze", "run", "verdict"))
    ap.add_argument("--numbers", type=Path)
    ap.add_argument("--engine", type=Path)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.what == "freeze":
        FROZEN.write_text(json.dumps({
            "sha256": {n: sha(HERE / n) for n in ("survivor.lua", "play.py", "final.py")}, "numbers": json.loads(a.numbers.read_text()),
            "game": GAME, "map": MAP, "level": f"Chicken: {LEVEL}", "seeds": list(SEEDS), "minutes": MINUTES}, indent=1) + "\n")  # fmt: skip
        return print(FROZEN.read_text())
    frozen = json.loads(FROZEN.read_text())
    if any(sha(HERE / n) != h for n, h in frozen["sha256"].items()):
        raise SystemExit("the code is not the frozen code")
    book = a.out / "final.jsonl"
    done = (
        [json.loads(line) for line in book.read_text().splitlines()]
        if book.exists()
        else []
    )
    if a.what == "run":
        a.out.mkdir(parents=True, exist_ok=True)
        have = {(r["bot"], r["seed"]) for r in done}

        def one(job):
            bot, seed = job
            r = play(
                a.engine.resolve(),
                a.data.resolve(),
                LEVEL,
                seed,
                bot,
                frozen["numbers"],
                MINUTES,
                a.out,
            )
            if (
                r["minutes"] is None
            ):  # a broken match: once more, same seed, and reported
                r = play(
                    a.engine.resolve(),
                    a.data.resolve(),
                    LEVEL,
                    seed,
                    bot,
                    frozen["numbers"],
                    MINUTES,
                    a.out,
                ) | {"repeated": True}
            with open(book, "a") as f:
                f.write(json.dumps(r) + "\n")
            print(json.dumps(r), flush=True)

        with ThreadPoolExecutor(2) as pool:
            list(
                pool.map(
                    one,
                    [
                        (b, s)
                        for s in SEEDS
                        for b in ("ours", "CAI")
                        if (b, s) not in have
                    ],
                )
            )
        return None
    alive = {
        b: sum(r["alive_at_end"] for r in done if r["bot"] == b)
        for b in ("ours", "CAI")
    }
    if len(done) != 2 * len(SEEDS):
        raise SystemExit(f"{len(done)} of {2 * len(SEEDS)} matches played")
    verdict = (
        "PASS" if alive["ours"] >= NEEDED and alive["ours"] > alive["CAI"] else "FAIL"
    )
    (HERE / "results" / "final.json").write_text(
        json.dumps(
            {
                "verdict": verdict,
                "survived_30_minutes": alive,
                "needed": NEEDED,
                "matches": sorted(done, key=lambda r: (r["bot"], r["seed"])),
            },
            indent=1,
        )
        + "\n"
    )
    return print(verdict, alive)


if __name__ == "__main__":
    sys.exit(main())
