"""Reproduce the scripted target association checks on a given checkout."""

import itertools
import math
import sys
from collections import Counter
from pathlib import Path


def bar(angle, width):
    x = 0.475 + angle / 80
    return x, 0.30, x + width, 0.31


def main(root):
    sys.path.insert(0, str(root / "devtools" / "survival"))
    import supervisor as sup

    counts = Counter()
    for angle, share, noise, case in itertools.product(
        (-32, -24, 24, 32),
        (0.0, 0.55, 1.0, 1.35),
        (-4, 0, 4),
        ("regular", "shrinking", "absent"),
    ):
        s = sup.Supervisor()
        s.state = sup.FACE
        for t in (0, 0.2):
            s.focus.see(t, [bar(angle, 0.05)])
        target = s.focus.choose()
        before = 350 if angle > 0 else 10
        s._turn(angle, "scripted turn")
        s.turner.ask(angle, before)
        actual = angle * share
        expected = bar(angle - actual, 0.05 if case == "regular" else 0.014)
        # A nearby opponent stays visible on the opposite side.
        full = [bar(-math.copysign(27, angle), 0.06)]
        short = [bar(-math.copysign(35, angle), 0.012)]
        if case == "regular":
            full.append(expected)
        if case == "shrinking":
            short.append(expected)
        obs = sup.Obs(
            0.5,
            health=1.0,
            boxes=full,
            short=short,
            heading=(before + angle) % 360,
            seen_heading=(before + actual + noise) % 360,
        )
        s._see(obs)
        counts[case + "_cases"] += 1
        if target.seen == obs.t:
            if case == "absent":
                counts["false_matches"] += 1
            elif math.isclose(
                target.left, (expected[0] - 0.5) * 80, abs_tol=1e-6
            ) and math.isclose(target.wide, expected[2] - expected[0]):
                counts[case + "_correct"] += 1
    print(dict(counts))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
