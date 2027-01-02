"""Crafter pickaxe player. Only the RGB frame and inventory reach the controller."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, List

from ..adapter import ActionSpec, GameAdapter, Observation, Policy
from ..crafter_policy import LIMIT as MAX_STEPS

GOAL = "make_wood_pickaxe"


class CrafterAdapter(GameAdapter):
    game_id = "crafter"

    def __init__(self, render: str = "human") -> None:
        super().__init__()
        self.render = render
        self.env = self.screen = None
        self.steps = 0
        self.done = self.success = False
        self.outcome = ""

    def reset(self, seed: int, challenge: str) -> Observation:
        import crafter

        self.stop()
        self.env = crafter.Env(size=(64, 64), seed=seed, length=MAX_STEPS)
        self.image = self.env.reset()
        self.info: Dict[str, Any] = {}
        self.steps = 0
        self.done = self.success = False
        self.outcome = ""
        if self.render == "human":
            import pygame

            pygame.display.init()
            self.screen = pygame.display.set_mode((512, 512))
            self.clock = pygame.time.Clock()
            self._show()
        return self.observe()

    def _show(self) -> None:
        import pygame

        # Scale the actual observation. Asking the simulator to render again
        # can advance its random stream and change the episode.
        surface = pygame.image.frombuffer(self.image.tobytes(), (64, 64), "RGB")
        pygame.transform.scale(
            surface.convert(self.screen), self.screen.get_size(), self.screen
        )
        pygame.display.set_caption(
            f"Crafter · Make a wooden pickaxe · {self.steps}/{MAX_STEPS}"
        )
        pygame.display.flip()
        self.clock.tick(3)

    def observe(self) -> Observation:
        return Observation(self.steps, time.monotonic(), self.image, self.info)

    def allowed_actions(self) -> List[ActionSpec]:
        # Action 0 (noop) advances the game. Release must never do that.
        return [ActionSpec("move", -1, 16, neutral=-1)]

    def step(self, action: Dict[str, float]) -> None:
        move = int(round(action["move"]))
        if self.done or self.env is None or move < 0:
            return
        if self.screen is not None:
            import pygame

            if any(e.type == pygame.QUIT for e in pygame.event.get()):
                self.done, self.outcome = True, "window closed"
                return
        self.image, _, done, info = self.env.step(move)
        self.steps += 1
        self.info = {"inventory": dict(info["inventory"])}
        dead = bool(info["inventory"]["health"] <= 0)
        self.success = bool(info["achievements"][GOAL] > 0) and not dead
        self.done = self.success or dead or bool(done) or self.steps >= MAX_STEPS
        if self.success:
            self.outcome = "made a wooden pickaxe"
        elif self.done:
            self.outcome = "game over" if dead or self.steps < MAX_STEPS else "time up"
        if self.screen is not None:
            self._show()

    def status(self) -> Dict[str, Any]:
        return {
            "done": self.done,
            "success": self.success,
            "steps": self.steps,
            "outcome": self.outcome,
        }

    def stop(self) -> None:
        if self.screen is not None:
            import pygame

            pygame.display.quit()
            self.screen = None
        close = getattr(self.env, "close", None)
        self.env = None
        if close:
            close()


def make_policy(folder: Path) -> Callable[[GameAdapter], Policy]:
    def factory(adapter: GameAdapter) -> Policy:
        from ...ai_training import export as ex

        model, _ = ex.load_bundle(folder, expected_architecture="crafter_policy")
        started = False

        def policy(obs: Observation) -> Dict[str, float]:
            nonlocal model, started
            if started and obs.frame_id == 0:
                model, _ = ex.load_bundle(
                    folder, expected_architecture="crafter_policy"
                )
            started = True
            return {"move": float(model.act(obs.image, obs.info))}

        return policy

    return factory
