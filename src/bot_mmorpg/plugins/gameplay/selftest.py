"""MMORPG self-test: record -> train -> check -> play in a pretend MMORPG, with no real game and no real keys.

    python -m bot_mmorpg.plugins.gameplay.selftest [--data-root DIR] [--minutes 4]

What it proves on the PC it runs on (the installer's CI job runs it with the *installed* app's own Python): the
player's recording path, the approved training plan in its own process, the honest check and the playing path work
together, end to end.

The pretend MMORPG is drawn here and reacts: a path to follow by turning the camera with the right mouse button,
enemies to click and then hit with skill 1 each time it is ready, chests to open with E. A wrong press costs a second,
like clicking the ground or using a skill on nothing in a real game, so pressing at random gets nowhere. A pretend
player with a human's reaction time shows how. Then the AI plays new worlds by itself, from the picture only, and is scored like the player:
enemies beaten, chests opened, time on the path. Keys and mouse go to the pretend game, never to Windows.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

W, H = 160, 90
SCREEN = (1920, 1080)
COOLDOWN = 8  # moments (0.8 s) between two hits
OOPS = 10  # a wrong press: a second in which clicks and skills do nothing
TRAIN_LIMIT_S = 20 * 60  # the self-test's training takes about 3 minutes on a normal PC
TURN = 70.0  # mouse counts per moment at full turn


class PretendGame:
    """``tick(hold, taps, dx, at)`` applies one moment of input; ``picture()`` shows the result."""

    def __init__(self, seed: int = 0):
        self.rnd = random.Random(seed)
        self.heading = self.bend = (
            0.0  # where the path goes: -1 left .. 1 right; turning brings it to the middle
        )
        self.bend_left = 0
        self.thing: Optional[str] = None
        self.at, self.hp, self.clicked = (0, 0), 0, False
        self.wait, self.ready_in, self.age, self.busy = 15, 0, 0, 0
        self.beaten = self.opened = self.on_path = self.ticks = 0

    def tick(self, hold: Set[str], taps: List[str], dx: float, at: Tuple[float, float]) -> None:  # fmt: skip
        self.ticks += 1
        self.age += 1
        if self.bend_left <= 0:
            self.bend, self.bend_left = self.rnd.choice([-0.05, 0.0, 0.05]), self.rnd.randint(10, 25)  # fmt: skip
        self.bend_left -= 1
        turned = dx / TURN * 0.12 if "RMB" in hold else 0.0
        self.heading = max(-1.0, min(1.0, self.heading + (self.bend if "W" in hold else 0.0) - turned))  # fmt: skip
        self.on_path += "W" in hold and abs(self.heading) < 0.4
        self.ready_in = max(0, self.ready_in - 1)
        x, y = at[0] * W, at[1] * H
        on_enemy = self.thing == "enemy" and abs(x - self.at[0]) <= 14 and abs(y - self.at[1]) <= 14  # fmt: skip
        wrong = (
            ("LMB" in taps and not on_enemy)
            or ("1" in taps and not (self.thing == "enemy" and self.clicked))
            or ("E" in taps and self.thing != "chest")
        )
        self.busy = OOPS if wrong else max(0, self.busy - 1)
        if self.thing is None:
            self.wait -= 1
            if self.wait <= 0:
                self.thing = self.rnd.choice(["enemy", "enemy", "chest"])
                self.at = (self.rnd.randint(18, W - 18), self.rnd.randint(16, 56))
                self.hp, self.clicked, self.age = 3, False, 0
        elif self.busy:
            pass
        elif self.thing == "enemy":
            if "LMB" in taps:
                self.clicked = True
            if "1" in taps and self.clicked and self.ready_in == 0:
                self.hp, self.ready_in = self.hp - 1, COOLDOWN
            if self.hp <= 0:
                self.beaten += 1
                self._gone()
        elif "E" in taps:
            self.opened += 1
            self._gone()

    def _gone(self) -> None:
        self.thing, self.wait = None, self.rnd.randint(8, 25)

    def picture(self):
        import numpy as np

        img = np.zeros((H, W, 3), np.uint8)
        img[:30] = (90, 130, 180)  # the sky
        img[30:] = (50, 95 + self.rnd.randint(-5, 5), 45)  # the grass
        for row in range(30, H):  # the path, wider when closer
            near = (row - 30) / (H - 30)
            mid = W / 2 + self.heading * 60 * (1 - near * 0.5)
            half = 5 + 18 * near
            img[row, max(0, int(mid - half)) : max(0, int(mid + half))] = (190, 165, 110)  # fmt: skip
        if self.thing:
            x, y = self.at
            color = (215, 40, 35) if self.thing == "enemy" else (225, 190, 40)
            if self.clicked:  # the ring around your target
                img[y - 12 : y + 12, x - 12 : x + 12] = (250, 250, 250)
            img[y - 9 : y + 9, x - 9 : x + 9] = color
        ready = self.ready_in == 0
        img[H - 13 : H - 3, 70:80] = (70, 200, 250) if ready else (45, 45, 60)  # the skill button  # fmt: skip
        return img


class PretendPlayer:
    """Plays the pretend game like a person: reacts after 0.2-0.4 s, clicks nearly in the middle, taps are short."""

    def __init__(self, seed: int = 0):
        self.rnd = random.Random(seed)
        self.react = 3
        self.saw: Any = None

    def decide(self, g: PretendGame) -> Tuple[Set[str], List[str], float, Tuple[float, float]]:  # fmt: skip
        hold: Set[str] = set()
        taps: List[str] = []
        dx = 0.0
        if g.thing != self.saw or g.age == 0:
            self.saw, self.react = g.thing, self.rnd.randint(2, 4)
        at = ((g.at[0] + self.rnd.randint(-2, 2)) / W, (g.at[1] + self.rnd.randint(-2, 2)) / H)  # fmt: skip
        if g.thing == "enemy":  # stop, click it, hit it when the skill is ready
            if self.react > 0:
                self.react -= 1
            elif not g.clicked:
                taps, self.react = ["LMB"], 2
            elif g.ready_in == 0:
                taps, self.react = ["1"], 1
        else:
            hold.add("W")
            if abs(g.heading) > 0.15:
                hold.add("RMB")
                dx = max(-1.0, min(1.0, g.heading * 2.0)) * TURN + self.rnd.gauss(0, 4)
            if g.thing == "chest":
                if self.react > 0:
                    self.react -= 1
                else:
                    taps, self.react = ["E"], 3
        return hold, taps, dx, at


class _Clock:
    """Fast time: sleeping only moves the clock, so minutes of play are recorded in seconds."""

    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += max(0.0, s)


class _Seat:
    """The pretend player at the pretend game, in the shape the recorder expects: ``read()`` and ``take()``."""

    def __init__(self, seed: int):
        self.game, self.player = PretendGame(seed), PretendPlayer(seed + 1)
        self.down: Set[str] = set()
        self.mouse_at = (SCREEN[0] // 2, SCREEN[1] // 2)

    def read(self):
        return self.game.picture()

    def take(self):
        from .inputs import Look

        hold, taps, dx, at = self.player.decide(self.game)
        self.game.tick(hold, taps, dx, at)
        fresh = (hold - self.down) | set(taps)
        mouse = {"LMB": "left", "RMB": "right"}
        look = Look(
            keys=(hold | set(taps)) - set(mouse),
            buttons={mouse[k] for k in hold | set(taps) if k in mouse},
            typed=[mouse.get(k, k) for k in sorted(fresh)],
        )
        look.dx = int(round(dx))
        if "LMB" in taps:  # the mouse stays where the player clicked last
            self.mouse_at = (int(at[0] * SCREEN[0]), int(at[1] * SCREEN[1]))
            look.click_at = self.mouse_at
        self.down = hold
        return look

    def cursor(self) -> Tuple[int, int, bool]:
        return (*self.mouse_at, "RMB" not in self.down)


class _PretendHands:
    """Receives the AI's key presses and mouse moves instead of Windows."""

    def __init__(self) -> None:
        self.down: Set[str] = set()
        self.taps: List[str] = []
        self.dx, self.at = 0, (0.5, 0.5)

    def key(self, name: str, down: bool) -> None:
        if down:
            self.down.add(name)
            self.taps.append(name)
        else:
            self.down.discard(name)

    def button(self, name: str, down: bool) -> None:
        self.key({"left": "LMB", "right": "RMB", "middle": "MMB"}.get(name, name), down)

    def move(self, dx: int, dy: int) -> None:
        self.dx += dx

    def cursor(self, x: int, y: int) -> None:
        self.at = (x / SCREEN[0], y / SCREEN[1])

    def wheel(self, steps: int) -> None:
        pass

    def moment(self) -> Tuple[Set[str], List[str], int, Tuple[float, float]]:
        out = (set(self.down), self.taps, self.dx, self.at)
        self.taps, self.dx = [], 0
        return out


def play(decide, seed: int, minutes: float = 2.0) -> Dict[str, Any]:
    """The AI plays a new pretend world, through the same ``KeysPlayer`` as ▶ Play my game."""
    from .game_window import Window
    from .run_mine import KeysPlayer

    game, hands = PretendGame(seed), _PretendHands()
    player = KeysPlayer(hands, cursor=lambda: (0, 0, "RMB" not in hands.down))
    win = Window(1, "pretend MMORPG", "pretend", (0, 0, *SCREEN))
    n = int(minutes * 600)
    for i in range(n):
        now = i / 10.0
        player.step(decide(game.picture()), win, now)
        hold, taps, dx, at = hands.moment()
        game.tick(hold, taps, dx, at)
        player.hands.tick(now + 0.07)  # the finger lets go
    player.release_all()
    return {"beaten": game.beaten, "opened": game.opened, "on_path": round(game.on_path / n, 3),
            "left_down": sorted(hands.down)}  # fmt: skip


def person(seed: int, minutes: float = 2.0) -> Dict[str, Any]:
    """What the pretend player reaches in the same world."""
    seat = _Seat(seed)
    seat.player = PretendPlayer(seed + 77)
    n = int(minutes * 600)
    for _ in range(n):
        seat.take()
    g = seat.game
    return {"beaten": g.beaten, "opened": g.opened, "on_path": round(g.on_path / n, 3)}


def record(data_root: Path, minutes: float, seed: int, name: str = "self test") -> Tuple[str, int]:  # fmt: skip
    from ..ai_training import dataset as ds
    from . import teach_me

    dataset_id = teach_me.dataset_id_for(name) + f"-{seed}"
    seat, clock = _Seat(seed), _Clock()

    def writer(classes: List[str]):
        w = ds.DatasetWriter(
            data_root / "premium" / "datasets", dataset_id, purpose="self-test (a pretend game)", game_id="custom",
            platform_id="steam_pc", label_classes=classes, source="selftest",
        )  # fmt: skip
        w.manifest["game"] = name
        return w

    n, _ = teach_me.record(writer_factory=writer, source=seat, watcher=seat, cursor=seat.cursor, layout="mmorpg",
                           seconds=minutes * 60, sleep=clock.sleep, clock=clock.now)  # fmt: skip
    return dataset_id, n


def run(data_root: Path, minutes: float = 4.0, seed: int = 0, worlds: int = 3) -> Dict[str, Any]:  # fmt: skip
    """Returns a report; ``report["ok"]`` is the verdict. Raises only for a broken install."""
    from . import run_mine, teach_mmo

    t0 = time.monotonic()
    report: Dict[str, Any] = {"steps": {}}

    # 1. record
    dataset_id, n = record(data_root, minutes, seed)
    report["steps"]["record"] = {"pictures": n, "s": round(time.monotonic() - t0, 1)}

    # 2. train with the approved plan (in its own process), 3. check
    t1 = time.monotonic()
    plan = teach_mmo.make_plan(data_root, dataset_id, "self test", "quick")
    trainer = teach_mmo.MmoTrainer(data_root)
    trainer.start(plan, plan["plan_hash"])
    said = None
    while trainer.busy():
        time.sleep(0.2)
        now = trainer.status().get("progress") or {}
        step = (now.get("stage"), now.get("epoch"))
        if step != said:  # a slow or stuck PC must be visible in the log
            said = step
            print(f"[self-test] {round(time.monotonic() - t0)} s: {step[0]} {step[1] or ''}", file=sys.stderr, flush=True)  # fmt: skip
        if time.monotonic() - t1 > TRAIN_LIMIT_S:
            trainer.cancel()
            raise RuntimeError(f"training was not finished after {TRAIN_LIMIT_S // 60} minutes (last step: {said})")  # fmt: skip
    st = trainer.status()
    if st.get("phase") != "trained":
        raise RuntimeError(f"training failed: {st.get('error')} {st.get('log') or ''}")
    report["steps"]["train"] = {
        "accepted": st["accepted"], "rounds": plan["epochs"], "test": st.get("test"), "baseline": st.get("baseline"),
        "keys": st.get("keys"), "look": st.get("look"), "aim": st.get("aim"), "too_rare": st.get("too_rare"),
        "s": round(time.monotonic() - t1, 1),
    }  # fmt: skip
    if not st["accepted"]:
        report.update(ok=False, why="the AI did not beat a guess without looking")
        return report

    # 4. the AI plays new worlds by itself
    t2 = time.monotonic()
    brain = run_mine._load_mover(Path(st["bundle"]))
    rows = []
    for k in range(worlds):
        brain.reset()
        rows.append({"ai": play(brain.decide, seed + 1000 + k), "person": person(seed + 1000 + k)})  # fmt: skip
    total = {who: {k: round(sum(r[who][k] for r in rows), 3) for k in ("beaten", "opened", "on_path")}
             for who in ("ai", "person")}  # fmt: skip
    share = {k: round(total["ai"][k] / max(total["person"][k], 1e-6), 2) for k in total["person"]}  # fmt: skip
    left_down = [k for r in rows for k in r["ai"]["left_down"]]
    report["steps"]["play"] = {**total, "share": share, "keys_left_down": left_down,
                               "s": round(time.monotonic() - t2, 1)}  # fmt: skip
    # the rule: at least half of what the player reaches, in each of the three jobs, and no key stays down
    report["ok"] = all(v >= 0.5 for v in share.values()) and not left_down
    if not report["ok"]:
        report["why"] = "the AI did not play the new worlds well enough"
    report["seconds"] = round(time.monotonic() - t0, 1)
    return report


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-root", default=None, help="default: a temporary folder")
    ap.add_argument("--minutes", type=float, default=4.0, help="minutes of pretend play to learn from")  # fmt: skip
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
