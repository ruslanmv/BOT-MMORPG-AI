"""Smart Base factory (development only): build, version and list Smart Bases.

    .venv/bin/python devtools/sim_games/base_factory.py list
    .venv/bin/python devtools/sim_games/base_factory.py build racing
    .venv/bin/python devtools/sim_games/base_factory.py build racing --leave-out stk_karts

`build` pools the family's free-game recordings (every game in equal shares, so
earlier games are replayed and not forgotten), trains one shared MobileNetV3-Small
with an answer slice per game, and writes a NEW version folder
(.dev-data/sims/smartbase/store/<id>/vN): backbone.safetensors + base_manifest.json.
Earlier versions are never touched. Licence Apache-2.0, author Ruslan Magana
Vsevolodovna (ruslanmv.com); every source game and its licence is listed.

Uploading (B3) and using a base in the app (B4) are separate steps.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "src"))

import base_benchmark as bb  # noqa: E402

from bot_mmorpg.plugins.ai_training.smartbase import cache  # noqa: E402
from bot_mmorpg.plugins.ai_training.smartbase.schemas import FAMILIES  # noqa: E402

STORE = REPO / ".dev-data" / "sims" / "smartbase" / "store"

# sim -> (recordings used for bases, licence of the game, official site)
GAMES = {
    "stk_karts": ("stkk-tr-*", "GPL-3.0", "https://supertuxkart.net/"),
    "metadrive": ("md-labels,md-traffic2,md-heavy", "Apache-2.0", "https://metadriverse.github.io/metadrive/"),
    "carracing": ("cr-train", "MIT", "https://gymnasium.farama.org/"),
    "highway": ("hw-train,fac-hw-train", "MIT", "https://github.com/Farama-Foundation/HighwayEnv"),
    "flightgear": ("fg-train", "GPL-2.0", "https://www.flightgear.org/"),
    "lunar": ("fac-lunar-*-train", "MIT", "https://gymnasium.farama.org/"),
    "flare": ("flare-train", "CC-BY-SA-3.0", "https://flarerpg.org/"),
    "nethack": ("fac-nethack-*-train", "NetHack GPL", "https://www.nethack.org/"),
    "kaz": ("fac-kaz-*-train", "MIT", "https://pettingzoo.farama.org/"),
    "luanti": ("mt-train,mt-train2", "LGPL-2.1 / CC-BY-SA-3.0", "https://www.luanti.org/"),
    "crafter": ("crafter-train,fac-crafter-*-train", "MIT", "https://github.com/danijar/crafter"),
    "miniworld": ("fac-miniworld-*-train", "Apache-2.0", "https://github.com/Farama-Foundation/Miniworld"),
    "vizdoom": ("fac-vizdoom-*-train", "MIT + Freedoom BSD", "https://vizdoom.farama.org/"),
}  # fmt: skip

FAMILY_GAMES = {
    "racing": ["stk_karts", "metadrive", "carracing", "highway"],
    "flying": ["flightgear", "lunar"],
    "rpg": ["flare", "nethack", "kaz"],
    "openworld": ["luanti", "crafter", "miniworld"],
    "shooter": ["vizdoom"],
}
FAMILY_GAMES["universal"] = sorted({g for gs in FAMILY_GAMES.values() for g in gs})


def next_version(base_id: str) -> str:
    have = [
        int(p.name[1:]) for p in (STORE / base_id).glob("v*") if p.name[1:].isdigit()
    ]
    return f"v{max(have, default=0) + 1}"


def build(
    family: str, leave_out: list, epochs: int, cap: int, benchmark_file=None
) -> dict:
    if family not in FAMILIES:
        raise SystemExit(f"family must be one of {FAMILIES}")
    games = [g for g in FAMILY_GAMES[family] if g not in leave_out]
    tasks, sources = {}, []
    for g in games:
        spec, lic, site = GAMES[g]
        try:
            runs = bb.runs_of(spec)
        except SystemExit as e:
            print(f"skip {g}: {e}", flush=True)
            continue
        tasks[g] = bb.load_task(g, runs, cap, True, 0)
        sources.append(
            {
                "game": g,
                "license": lic,
                "official_site": site,
                "pictures": int(len(tasks[g][1])),
                "recordings": [r.name for r in runs],
            }
        )
        print(f"{g}: {len(tasks[g][1])} pictures", flush=True)
    if not tasks:
        raise SystemExit(f"no recordings for the {family} family")
    t0 = time.time()
    base = bb.pretrain_base(tasks, epochs, seed=1234)
    base_id = f"smartbase-{family}-mobilenet"
    version = next_version(base_id)
    prev = f"v{int(version[1:]) - 1}" if version != "v1" else None
    bench = (
        json.loads(Path(benchmark_file).read_text()).get("summary")
        if benchmark_file
        else {}
    )
    ref = cache.write_base(
        base["features"],
        STORE / base_id / version,
        family=family,
        architecture=bb.ARCH,
        version=version,
        sources=sources,
        input_shape=[bb.SIZE[1], bb.SIZE[0], 3],
        benchmark={
            "left_out": leave_out,
            "loss_per_epoch": base["loss_per_epoch"],
            **({"leave_one_out": bench} if bench else {}),
        },
        parent=prev,
    )
    return {
        "ref": ref,
        "folder": str(STORE / base_id / version),
        "seconds": round(time.time() - t0),
    }


def list_store() -> list:
    out = []
    for folder in sorted(STORE.glob("smartbase-*/v*")):
        try:
            man = cache.read_checked(folder)
        except Exception as e:  # report, never hide
            out.append({"folder": str(folder), "error": str(e)})
            continue
        out.append(
            {
                "id": man["id"],
                "version": man["version"],
                "sources": [s["game"] for s in man["sources"]],
                "benchmark": man.get("benchmark"),
                "license": man["license"],
                "folder": str(folder),
            }
        )
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("family", choices=FAMILIES)
    b.add_argument(
        "--leave-out", nargs="*", default=[], help="games kept out (for a fair test)"
    )
    b.add_argument("--epochs", type=int, default=6)
    b.add_argument("--cap", type=int, default=2500)
    b.add_argument(
        "--benchmark", help="a base_benchmark results.json to record on the card"
    )
    sub.add_parser("list")
    a = p.parse_args(argv)
    if a.cmd == "list":
        print(json.dumps(list_store(), indent=1))
        return 0
    print(
        json.dumps(build(a.family, a.leave_out, a.epochs, a.cap, a.benchmark), indent=1)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
