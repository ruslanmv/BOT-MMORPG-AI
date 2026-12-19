"""Play mode (G07) with the G05 CarRacing driver, end to end (development only).

Registers the CarRacing student that passed its pre-declared closed-loop test
(docs/g05-carracing-driving.md: 0.58 of unseen tracks, never on grass) as a Play policy, starts
it through :class:`bot_mmorpg.plugins.gameplay.play.PlayManager`, polls the status and presses
Stop after ``--stop-after`` seconds, then checks that the controls were released.

    PY=.dev-data/sims/venv-metadrive/bin/python
    xvfb-run -a $PY devtools/sim_games/play_carracing.py --bundle B --seed 305 --stop-after 8
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from bot_mmorpg.plugins.gameplay.play import PlayManager, PlayPolicy  # noqa: E402

EVIDENCE = "docs/g05-carracing-driving.md (final test PASS: 0.58 of 10 unseen tracks, grass 0.00)"


def carracing_policy(bundle: str) -> PlayPolicy:
    import cr_drive as cd

    student = cd.Student(Path(bundle))
    return PlayPolicy(
        policy_id="carracing-g05-v1",
        game_id="carracing",
        title="CarRacing: steers from the picture",
        source="hybrid",  # learned steering + a simple shared speed rule
        evidence=EVIDENCE,
        adapter_factory=cd.CarRacingAdapter,
        policy_factory=lambda ad: cd.make_policy(
            "student", ad, random.Random(0), student
        ),
        max_steps=cd.STEPS + 5,
        notes="steering learned from the 96x84 picture; speed by a simple rule",
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--bundle", required=True)
    p.add_argument("--seed", type=int, default=305)
    p.add_argument("--stop-after", type=float, default=8.0)
    p.add_argument("--data-root", default=".dev-data/play")
    a = p.parse_args(argv)
    m = PlayManager(Path(a.data_root))
    m.register(carracing_policy(a.bundle))
    print(json.dumps(m.policies()))
    print(json.dumps(m.start("carracing-g05-v1", seed=a.seed)))
    t0 = time.time()
    while time.time() - t0 < a.stop_after:
        time.sleep(1)
        print(json.dumps(m.status()))
    st = m.stop()
    print("STOP", json.dumps(st))
    ok = st["state"] in ("stopped", "finished") and not st.get("error")
    print("controls released after stop:", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
