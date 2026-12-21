"""SuperTuxKart player for ▶ Play (pystk2, SuperTuxKart GPL-3.0; free, offline, local only).

The same set-up as the tested Kart Pilot (devtools/sim_games/stk_pilot.py, docs/stk-runnable-design.md): the pilot
looks at the 3D picture (last 4 frames) and the minimap and chooses the steering; speed follows the shared rule.
One lap on a track picked from the seed; no rescue. Runs through the G04 ControlLoop with Stop.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, List

from .. import kart_pilot as kp
from ..adapter import ActionSpec, GameAdapter, Observation

TRACKS = [
    "candela_city",
    "cocoa_temple",
    "snowmountain",
    "xr591",
    "ravenbridge_mansion",
    "sandtrack",
    "scotland",
    "volcano_island",
]  # fmt: skip  (tracks it never trained on)
MAX_STEPS = 3000
STUCK_STEPS = 150
_INIT = {"done": False}


class SuperTuxKartAdapter(GameAdapter):
    game_id = "supertuxkart"

    def __init__(self, width: int = 1280, height: int = 720) -> None:
        super().__init__()
        import pystk2

        if not _INIT["done"]:  # pystk2 can be initialised once per process
            cfg = pystk2.GraphicsConfig.hd()
            cfg.screen_width, cfg.screen_height = width, height
            pystk2.init(cfg)
            _INIT["done"] = True
        self.pystk2 = pystk2
        self.race = None

    def reset(self, seed: int, challenge: str) -> Observation:
        pk = self.pystk2
        rc = pk.RaceConfig(
            track=TRACKS[seed % len(TRACKS)], num_kart=1, laps=1, seed=seed
        )
        rc.players[0].controller = pk.PlayerConfig.Controller.PLAYER_CONTROL
        self.race = pk.Race(rc)
        self.race.start()
        tr = pk.Track()
        tr.update()
        self.nodes, self.dists, self.widths = (
            tr.path_nodes,
            tr.path_distance,
            tr.path_width,
        )
        self.length = float(tr.length)
        self.state, self.action = pk.WorldState(), pk.Action()
        self.frame, self.steps, self.confirmed, self.last_gain, self.best = (
            0,
            0,
            0,
            0,
            0.0,
        )
        self.done, self.finished, self.stuck = False, False, False
        return self.observe()

    def observe(self) -> Observation:
        import numpy as np

        self.state.update()
        k = self.state.karts[0]
        node = int(k.node)
        if 0 < node - self.confirmed <= 4:  # honest progress: segments in order
            self.confirmed, self.last_gain = node, self.steps
        self.best = max(
            self.best,
            float(self.dists[self.confirmed][1]) / self.length
            if self.confirmed
            else 0.0,
        )
        img = np.asarray(self.race.render_data[0].image)
        mmap = kp.minimap(self.nodes, self.widths, k.location, k.front)
        self.frame += 1
        return Observation(self.frame, time.monotonic(), img,
                           {"minimap": mmap, "speed": float(np.linalg.norm(k.velocity))})  # fmt: skip

    def allowed_actions(self) -> List[ActionSpec]:
        return [
            ActionSpec("steer", -1, 1),
            ActionSpec("accel", 0, 1),
            ActionSpec("brake", boolean=True),
        ]

    def step(self, action: Dict[str, float]) -> None:
        if self.done:
            return
        a = self.action
        a.steer, a.acceleration, a.brake = (
            float(action["steer"]),
            float(action["accel"]),
            bool(action["brake"]),
        )
        a.drift = a.nitro = a.rescue = False
        self.race.step(a)
        self.steps += 1
        k = self.state.karts[0]
        if int(k.finished_laps) >= 1 or k.has_finished_race:
            self.done, self.finished = True, True
        elif self.steps - self.last_gain > STUCK_STEPS and self.steps > 60:
            self.done, self.stuck = True, True
        elif self.steps >= MAX_STEPS:
            self.done = True

    def status(self) -> Dict[str, Any]:
        prog = 1.0 if self.finished else round(self.best, 3)
        out = (
            "finished the lap"
            if self.finished
            else (f"stuck at {round(prog * 100)}% of the lap" if self.stuck else "")
        )
        return {
            "done": self.done,
            "progress": prog,
            "steps": self.steps,
            "outcome": out,
        }

    def stop(self) -> None:
        try:
            if self.race is not None:
                self.race.stop()
                self.race = None
        except Exception:  # noqa: BLE001 - the game may already be gone
            pass


def make_policy(
    folder: Path, manifest: Dict[str, Any]
) -> Callable[[GameAdapter], Callable[[Observation], Dict[str, float]]]:
    """Factory: load the Kart Pilot (hash-checked, weights_only) and return the driving policy."""

    def factory(adapter: GameAdapter) -> Callable[[Observation], Dict[str, float]]:
        import torch

        model, _ = kp.load(Path(folder))
        feats: List[Any] = []

        def policy(obs: Observation) -> Dict[str, float]:
            views, maps = kp.to_tensors([obs.image], obs.info["minimap"])
            with torch.no_grad():
                feats.append(model.features(views)[0, 0])  # encode the new frame only
                del feats[: -kp.FRAMES]
                window = [feats[0]] * (kp.FRAMES - len(feats)) + feats
                steer = kp.STEER_BINS[
                    int(
                        model.forward_features(torch.stack(window)[None], maps).argmax(
                            1
                        )
                    )
                ]
            acc, brake = kp.speed_rule(obs.info["speed"])
            return {"steer": steer, "accel": acc, "brake": brake}

        return policy

    return factory


def ready() -> bool:
    import importlib.util

    return all(
        importlib.util.find_spec(m) is not None
        for m in ("pystk2", "torch", "torchvision")
    )


__all__ = ["SuperTuxKartAdapter", "make_policy", "ready", "TRACKS"]
