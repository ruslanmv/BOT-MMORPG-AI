"""CarRacing player for ▶ Play (CarRacing-v3, Gymnasium, MIT; free, offline, local only).

The same adapter and policy as the tested G05 driver (devtools/sim_games/cr_drive.py), trimmed to what the app
needs: the model steers from the picture (classes and steering values from the package's play_manifest.json),
gas and brake follow the shared speed rule. Runs through the G04 ControlLoop (clamped actions, watchdog,
controls released on every exit). gymnasium[box2d] is imported only when a game starts.
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

from ..adapter import ActionSpec, GameAdapter, Observation

STEPS = 1000
SKIP = 50  # the camera zooms in during the first steps
TARGET_SPEED = 30.0


def speed_rule(speed: float) -> Dict[str, float]:
    return {
        "gas": 0.5 if speed < TARGET_SPEED else 0.0,
        "brake": 0.4 if speed > TARGET_SPEED + 8 else 0.0,
    }


class CarRacingAdapter(GameAdapter):
    game_id = "carracing"

    def __init__(self, render: str = "human") -> None:
        super().__init__()
        import gymnasium as gym

        self.env = gym.make(
            "CarRacing-v3", render_mode=render
        )  # "human" opens the game window
        self.frame, self.steps, self.done, self.grass = 0, 0, False, 0

    def reset(self, seed: int, challenge: str) -> Observation:
        import numpy as np

        self.obs, _ = self.env.reset(seed=seed)
        self.frame, self.steps, self.done, self.grass = 0, 0, False, 0
        for _ in range(SKIP):
            self.obs, *_ = self.env.step(np.zeros(3, dtype=np.float32))
        return self.observe()

    def observe(self) -> Observation:
        h = self.env.unwrapped.car.hull
        return Observation(
            self.frame,
            time.monotonic(),
            self.obs[:84],
            {"speed": math.hypot(*h.linearVelocity)},
        )

    def allowed_actions(self) -> List[ActionSpec]:
        return [
            ActionSpec("steer", -1, 1),
            ActionSpec("gas", 0, 1),
            ActionSpec("brake", 0, 1),
        ]

    def step(self, action: Dict[str, float]) -> None:
        import numpy as np

        if self.done:
            return
        a = np.array(
            [action["steer"], action["gas"], action["brake"]], dtype=np.float32
        )
        self.obs, _r, term, trunc, _ = self.env.step(a)
        self.frame += 1
        self.steps += 1
        if all(len(w.tiles) == 0 for w in self.env.unwrapped.car.wheels):
            self.grass += 1
        self.done = bool(term or trunc) or self.steps >= STEPS

    def status(self) -> Dict[str, Any]:
        u = self.env.unwrapped
        n = max(1, len(u.track))
        return {"done": self.done, "progress": round(u.tile_visited_count / n, 4),
                "lap": bool(u.tile_visited_count >= n), "steps": self.steps,
                "grass_share": round(self.grass / max(1, self.steps), 4)}  # fmt: skip

    def evaluator_truth(self) -> Dict[str, Any]:
        return {}

    def stop(self) -> None:
        try:
            self.env.close()
        except Exception:  # noqa: BLE001 - closing a window that is already gone
            pass


def ease(previous: float, wanted: float, weight: float, max_step: float) -> float:
    """Turn the wheel like a hand does: part of the old position is kept and one step is never big."""
    want = weight * previous + (1 - weight) * wanted
    return max(previous - max_step, min(previous + max_step, want))


def make_policy(
    folder: Path, manifest: Dict[str, Any]
) -> Callable[[GameAdapter], Callable[[Observation], Dict[str, float]]]:
    """Factory: load the package's model (hash-checked, weights_only) and return the driving policy."""
    steer_values = (manifest.get("action_space") or [{}])[0].get("steer_classes") or {}
    controller = manifest.get("controller")
    # v2 packages (steering "smooth"): the classes are blended by confidence, then eased. v1 has no such block.
    smooth = controller.get("smooth_steering") if isinstance(controller, dict) else None

    def factory(adapter: GameAdapter) -> Callable[[Observation], Dict[str, float]]:
        import numpy as np
        import torch
        from PIL import Image

        from ...ai_training import export as ex

        model, man = ex.load_bundle(folder)
        model.eval()
        classes = man["label_schema"]["classes"]
        h, w = man["preprocessing"]["input_shape"][:2]
        with torch.no_grad():
            model(torch.zeros(1, 3, h, w))  # warm-up, so the first decision is not slow

        wheel = {"steer": 0.0}

        def policy(obs: Observation) -> Dict[str, float]:
            x = np.asarray(
                Image.fromarray(np.ascontiguousarray(obs.image)).resize((w, h))
            )
            with torch.no_grad():
                t = (
                    torch.from_numpy(x.copy()[None])
                    .permute(0, 3, 1, 2)
                    .float()
                    .div(255)
                )
                scores = model(t)[0]
            if smooth:
                p = torch.softmax(scores, 0).tolist()
                wanted = sum(
                    pi * float(steer_values.get(c, 0.0)) for pi, c in zip(p, classes)
                )
                steer = wheel["steer"] = ease(
                    wheel["steer"],
                    wanted,
                    float(smooth["previous_weight"]),
                    float(smooth["max_step"]),
                )
            else:
                steer = float(steer_values.get(classes[int(scores.argmax())], 0.0))
            return {
                "steer": steer,
                **speed_rule(obs.info["speed"]),
            }

        return policy

    return factory
