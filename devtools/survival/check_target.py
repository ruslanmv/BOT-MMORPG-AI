"""Offline control drill. Run against a checkout supplied as the only argument."""

import random
import sys
from collections import Counter
from pathlib import Path


def main(root):
    sys.path.insert(0, str(root / "devtools" / "survival"))
    import practice

    class Drill(practice.World):
        cleared = None

        def hit(self, *args, **kwargs):
            super().hit(*args, **kwargs)
            if not self.foes and self.cleared is None:
                self.cleared = self.t

        def look(self, *args, **kwargs):
            obs = super().look(*args, **kwargs)
            obs.seen_heading = obs.heading
            return obs

    total = Counter()
    for size in (1, 2, 3):
        counts = Counter()
        for i in range(20):
            seed = random.Random(f"combat-tracking-practice-v1/{size}/{i}").getrandbits(
                32
            )
            world = Drill(
                seed,
                f"{size} small",
                gain=(9.0, 12.0, 15.0, 17.0)[i % 4],
                stuck_camera=i % 3,
            )
            world.face = (i * 45) % 360
            result = practice.play(world, mission_s=40.0)
            walked = world.cleared is not None and any(
                t > world.cleared and action == "explore"
                for t, _, action, _ in result["seen"]
            )
            counts.update(
                cases=1,
                kills=world.dead_foes,
                won=result["won"],
                cleared_and_walked=int(
                    walked and not result["fell"] and result["end"] == "safe"
                ),
                losses=result["fell"],
                false_wins=int(result["false_win"]),
                handoffs=int("take over" in result["end"]),
            )
        print(size, dict(counts))
        total.update(counts)
    print("total", dict(total))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
