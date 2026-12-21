"""Miniworld player for ▶ Play (MiniWorld-OneRoom-v0, Farama, Apache-2.0; free, offline, local only).

The same player as the tested Miniworld hybrid (devtools/sim_games/mw_play.py, 20/20 new rooms): the published
"where is the red box?" model reads the first-person picture, and the package's fixed rule turns its answer
into a move (left -> turn left, right -> turn right, ahead -> forward, not visible -> turn left). Runs through
the G04 ControlLoop. gymnasium and miniworld are imported only when a game starts.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, List

from ..adapter import ActionSpec, GameAdapter, Observation

MAX_STEPS = 180  # the tested episode length
MOVES = ["turn_left", "turn_right", "move_forward"]
DEFAULT_RULE = {
    "left": "turn_left",
    "right": "turn_right",
    "ahead": "move_forward",
    "not_visible": "turn_left",
}


class MiniworldAdapter(GameAdapter):
    game_id = "miniworld"

    def __init__(self, render: str = "human") -> None:
        super().__init__()
        import gymnasium as gym
        import miniworld  # noqa: F401  (registers the MiniWorld environments)

        self.render = render
        self.env = gym.make("MiniWorld-OneRoom-v0", obs_width=160, obs_height=120,
                            render_mode=render, window_width=720, window_height=540)  # fmt: skip
        self.frame, self.steps, self.done, self.success = 0, 0, False, False

    def reset(self, seed: int, challenge: str) -> Observation:
        self.obs, _ = self.env.reset(seed=seed)
        self.frame, self.steps, self.done, self.success = 0, 0, False, False
        self._show()
        return self.observe()

    def _show(self) -> None:
        if self.render == "human":
            self.env.render()  # the game window the player watches

    def observe(self) -> Observation:
        return Observation(self.frame, time.monotonic(), self.obs, {})

    def allowed_actions(self) -> List[ActionSpec]:
        # one discrete move: 0 turn left, 1 turn right, 2 forward; -1 (neutral) = do nothing
        return [ActionSpec("move", -1, 2, neutral=-1)]

    def step(self, action: Dict[str, float]) -> None:
        act = int(round(action["move"]))
        if self.done or act < 0:
            return
        self.obs, r, term, trunc, _ = self.env.step(act)
        self.frame += 1
        self.steps += 1
        self._show()
        if term or trunc or self.steps >= MAX_STEPS:
            self.done, self.success = True, bool(term and r > 0)

    def status(self) -> Dict[str, Any]:
        return {"done": self.done, "success": self.success, "steps": self.steps,
                "outcome": "reached the red box" if self.success else ("time up" if self.done else "")}  # fmt: skip

    def stop(self) -> None:
        try:
            self.env.close()
        except Exception:  # noqa: BLE001 - closing a window that is already gone
            pass


def make_policy(
    folder: Path, manifest: Dict[str, Any]
) -> Callable[[GameAdapter], Callable[[Observation], Dict[str, float]]]:
    """Factory: load the package's model (hash-checked, weights_only) and return the hybrid policy."""
    rule = (manifest.get("action_space") or [{}])[0].get("rule") or DEFAULT_RULE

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
            model(torch.zeros(1, 3, h, w))  # warm-up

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
                cls = classes[int(model(t)[0].argmax())]
            return {"move": float(MOVES.index(rule.get(cls, "turn_left")))}

        return policy

    return factory
