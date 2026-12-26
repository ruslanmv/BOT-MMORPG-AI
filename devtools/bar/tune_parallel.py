"""One BAR tuning round with several profiles playing at once, each in its own write folder (bar_match.py --slot).

    python devtools/bar/tune_parallel.py --map "Comet Catcher Redux" --seeds 1-5 --out E:/botmmo-results/bar/tune-r3 \
        --parallel 3 game-hard botmmo-r3a botmmo-r3b

Same games as tune_round.sh (each profile vs default BARb, sides swapped, 20x, window off screen) but up to
--parallel matches run together: each profile writes its own infolog/replays in <out>/slots/<profile>, so the
results never mix (checked 2026-12-24: two matches at once, both winners read from their own logs). Prints the honest
summary (honest_score.py) of every profile at the end. Check system_health first: each match uses about one CPU core.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def match_cmd(profile: str, a) -> list:
    out = Path(a.out)
    return [sys.executable, str(HERE / "bar_match.py"), "--map", a.map, "--a", "BARb", "--a-profile", profile,
            "--b", "BARb", "--seeds", a.seeds, "--swap", "--speed", str(a.speed), "--timeout", str(a.timeout),
            "--window-pos=-3000,0", "--slot", str(out / "slots" / profile), "--out", str(out / f"{profile}.jsonl")]  # fmt: skip


def run(profile: str, a) -> int:
    out = Path(a.out)
    with open(out / f"{profile}.log", "w", encoding="utf-8") as log:
        return subprocess.run(
            match_cmd(profile, a), stdout=log, stderr=subprocess.STDOUT
        ).returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--map", required=True)
    ap.add_argument("--seeds", default="1-5")
    ap.add_argument("--out", required=True)
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--speed", type=int, default=20)
    ap.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="real seconds per match (default 1500, x parallel/2 when matches share the PC)",
    )
    ap.add_argument("profiles", nargs="+")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE.parents[0] / "windows_pc"))
    import gentle

    a.parallel = gentle.on_owner_pc("BAR matches", a.parallel, 2)
    if (
        a.timeout is None
    ):  # round 3: with 4 matches at once a game ran far below 20x and hit a 1500 s cap
        a.timeout = 1500 * max(1.0, a.parallel / 2)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=max(1, a.parallel)) as pool:
        codes = list(pool.map(lambda p: run(p, a), a.profiles))
    sys.path.insert(0, str(ROOT / "src"))
    from bot_mmorpg.plugins.ai_training import honest_score as hs

    for p in a.profiles:
        f = Path(a.out) / f"{p}.jsonl"
        rows = hs.load_rows(f) if f.exists() else []
        print(p, hs.score_rows(rows, expect=2 * len(hs_seeds(a.seeds)))["verdict"])
    return 0 if all(c == 0 for c in codes) else 1


def hs_seeds(text: str) -> list:
    out = []
    for part in text.split(","):
        x, _, y = part.partition("-")
        out += list(range(int(x), int(y or x) + 1))
    return out


if __name__ == "__main__":
    raise SystemExit(main())
