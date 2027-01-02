"""Private, held-out-from-training demonstrations for the Studio. No test replay."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from devtools.minigrid import doorkey, pilot

DEMOS = {"small": (8, 601), "large": (16, 602)}


def capture(source, out):
    from minigrid.envs import DoorKeyEnv
    from minigrid.wrappers import FullyObsWrapper
    from PIL import Image

    if (
        pilot.fingerprints(source)
        != json.loads((source / "freeze.json").read_text())["hashes"]
    ):
        raise ValueError("use the frozen practice version")
    report = json.loads((source / "report.json").read_text())
    if not all(report[str(size)]["passed"] for size in (8, 16)):
        raise ValueError("missing practice pass")
    out.mkdir(parents=True, exist_ok=True)
    for name in ("report.json", "freeze.json"):
        shutil.copyfile(source / name, out / name)
    for key, (size, seed) in DEMOS.items():
        dest = out / key
        dest.mkdir()
        player = doorkey.Player(json.loads((source / "model.pth").read_text()))
        env = FullyObsWrapper(
            DoorKeyEnv(
                size=size, render_mode="rgb_array", highlight=False, tile_size=40
            )
        )
        events = []
        try:
            obs, _ = env.reset(seed=seed)
            Image.fromarray(env.render()).save(dest / "0000.png")
            for step in range(1, pilot.LIMIT + 1):
                idx = player.act(obs["image"])
                obs, reward, terminated, truncated, _ = env.step(doorkey.CONTROLS[idx])
                Image.fromarray(env.render()).save(dest / f"{step:04d}.png")
                events.append(
                    dict(
                        step=step,
                        action=doorkey.ACTIONS[idx],
                        success=bool(terminated and reward > 0),
                    )
                )
                if terminated or truncated:
                    break
        finally:
            env.close()
        (dest / "events.json").write_text(json.dumps(events, indent=2))
        print(key, seed, events[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    capture(args.source, args.out)
