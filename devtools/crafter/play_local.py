"""Play one local episode with the Crafter research bundle. Close the window to stop."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from bot_mmorpg.plugins.gameplay.adapter import ControlLoop, EventRecorder
from bot_mmorpg.plugins.gameplay.games.crafter import (
    MAX_STEPS,
    CrafterAdapter,
    make_policy,
)


def play(folder, seed, headless):
    adapter = CrafterAdapter("headless" if headless else "human")
    policy = make_policy(folder)(adapter)
    loop = ControlLoop(adapter, policy, "hybrid", EventRecorder(), max_steps=MAX_STEPS)
    return loop.run(seed, "make_wood_pickaxe")["status"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=15501)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    print(json.dumps(play(args.folder, args.seed, args.headless)))
