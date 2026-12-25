"""MMORPG self-test: record -> train -> check -> play on a pretend game, with no real game and no real keys.

    python -m bot_mmorpg.plugins.gameplay.selftest [--data-root DIR] [--minutes 2]

What it proves on the PC it runs on (the installer's CI job runs it with the *installed* app's own Python): the
player's recording path, the approved training plan, the honest check and the playing path work together, end to end.
The "game" is a picture drawn here: a bright path shows where to walk, a red enemy calls for a skill, a blue chest for
the interact key. A pretend player reacts to it; the AI has to learn that from the pictures and then press the same
keys on scenes it never saw. Keys go to a list, never to Windows.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

W, H = 160, 90
WALK = {
    "forward": {"W"},
    "forward_left": {"W", "A"},
    "forward_right": {"W", "D"},
    "stand": set(),
}
EVENTS = {"enemy": "1", "chest": "E", "none": None}


class PretendGame:
    """Scenes that last a few pictures each; ``keys()`` is what the pretend player holds right now."""

    def __init__(self, seed: int = 0):
        self.rnd = random.Random(seed)
        self.left = 0
        self.walk, self.event = "forward", "none"

    def tick(self) -> None:
        if self.left <= 0:
            self.walk = self.rnd.choice(sorted(WALK))
            self.event = self.rnd.choice(["enemy", "chest", "none", "none"])
            self.left = self.rnd.randint(8, 16)
        self.left -= 1

    def picture(self):
        import numpy as np

        img = np.zeros((H, W, 3), np.uint8)
        img[:, :, 1] = 60 + self.rnd.randint(-6, 6)  # grass
        x = {"forward_left": 15, "forward": 65, "forward_right": 115}.get(self.walk)
        if x is not None:
            img[35:, x : x + 30] = (210, 190, 120)  # the path
        dx = self.rnd.randint(-4, 4)
        if self.event == "enemy":
            img[8:32, 68 + dx : 92 + dx] = (230, 30, 30)
        elif self.event == "chest":
            img[8:32, 20 + dx : 44 + dx] = (40, 60, 240)
        return img

    def keys(self) -> Set[str]:
        k = set(WALK[self.walk])
        if EVENTS[self.event]:
            k.add(EVENTS[self.event])
        return k


class _Clock:
    """Fast time: sleeping only moves the clock, so minutes of play are recorded in seconds."""

    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += max(0.0, s)


class _Source:
    def __init__(self, game: PretendGame):
        self.game = game

    def read(self):
        self.game.tick()
        return self.game.picture()


def run(data_root: Path, minutes: float = 2.0, seed: int = 0) -> Dict[str, Any]:
    """Returns a report; ``report["ok"]`` is the verdict. Raises only for a broken install."""
    from ..ai_training import dataset as ds
    from . import run_mine, teach_me, teach_mmo

    t0 = time.monotonic()
    report: Dict[str, Any] = {"steps": {}}

    # 1. record
    dataset_id = teach_me.dataset_id_for("self test")
    game, clock = PretendGame(seed), _Clock()

    def writer(classes: List[str]):
        return ds.DatasetWriter(
            data_root / "premium" / "datasets", dataset_id, purpose="self-test (a pretend game)", game_id="custom",
            platform_id="steam_pc", label_classes=classes, source="selftest",
        )  # fmt: skip

    n, _ = teach_me.record(
        writer_factory=writer, source=_Source(game), key_check=lambda: sorted(game.keys()), seconds=minutes * 60,
        layout="mmorpg", sleep=clock.sleep, clock=clock.now,
    )  # fmt: skip
    report["steps"]["record"] = {"pictures": n, "s": round(time.monotonic() - t0, 1)}

    # 2. train with the approved plan, 3. check
    t1 = time.monotonic()
    plan = teach_mmo.make_plan(data_root, dataset_id, "self test", "quick")
    trainer = teach_mmo.MmoTrainer(data_root)
    trainer.start(plan, plan["plan_hash"])
    while trainer.busy():
        time.sleep(0.2)
    st = trainer.status()
    if st.get("phase") != "trained":
        raise RuntimeError(f"training failed: {st.get('error')}")
    report["steps"]["train"] = {
        "accepted": st["accepted"], "test": st.get("test"), "baseline": st.get("baseline"),
        "s": round(time.monotonic() - t1, 1),
    }  # fmt: skip
    if not st["accepted"]:
        report.update(ok=False, why="the AI did not beat 'always do the usual'")
        return report

    # 4. play new scenes: the keys the AI holds or taps must be the ones the scene asks for
    down: Set[str] = set()
    tapped: Set[str] = set()

    def press(k: str) -> None:
        down.add(k.upper())
        tapped.add(k.upper())

    keys = run_mine.KeySender(press=press, release=lambda k: down.discard(k.upper()))
    mouse = run_mine.MouseSender(
        move=lambda dx, dy: None, press=lambda b: None, release=lambda b: None, scroll=lambda n: None,
    )  # fmt: skip
    move = run_mine._load_mover(Path(st["bundle"]))
    player = run_mine.MultiPlayer(keys, mouse, move.bindings)
    fresh, walk_ok, scenes, events, event_ok = PretendGame(seed + 1000), 0, 0, 0, 0
    for _ in range(40):
        fresh.left = 0
        fresh.tick()
        player.release_all()
        tapped.clear()
        for _ in range(4):  # the same scene for four decisions
            player.step(move(fresh.picture()))
        want = {k.upper() for k in WALK[fresh.walk]}
        scenes += 1
        walk_ok += (down & {"W", "A", "S", "D"}) == want
        if fresh.event != "none":
            events += 1
            event_ok += EVENTS[fresh.event] in tapped
    player.release_all()
    report["steps"]["play"] = {
        "walk_right": f"{walk_ok}/{scenes}", "skills_right": f"{event_ok}/{events}", "keys_left_down": sorted(down),
    }  # fmt: skip
    report["ok"] = (
        walk_ok >= 0.8 * scenes and event_ok >= 0.6 * max(events, 1) and not down
    )
    if not report["ok"]:
        report["why"] = "the AI did not press the right keys in new scenes"
    report["seconds"] = round(time.monotonic() - t0, 1)
    return report


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-root", default=None, help="default: a temporary folder")
    ap.add_argument("--minutes", type=float, default=2.0, help="minutes of pretend play to learn from")  # fmt: skip
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    if a.data_root:
        report = run(Path(a.data_root), a.minutes, a.seed)
    else:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) \
                else tempfile.TemporaryDirectory() as d:  # fmt: skip
            report = run(Path(d), a.minutes, a.seed)
    print(json.dumps(report, indent=1))
    print("SELF-TEST " + ("PASSED" if report.get("ok") else "FAILED"))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
