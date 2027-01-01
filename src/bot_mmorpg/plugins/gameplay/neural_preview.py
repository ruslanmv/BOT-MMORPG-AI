"""Private, offline model previews. The app supplies all code and fixed demo worlds."""

from __future__ import annotations

import time

from .adapter import ActionSpec, GameAdapter, Observation
from .games.crafter import MAX_STEPS
from .local_student import PreviewAdapter, _read
from .packages import _have
from .play import PlayPolicy

# Pin the exact student and report bytes in a reviewed change after each pass.
PINS = {}
FOLDER = "neural-previews"


def checked_model(directory, game):
    """Use only the model that passed. Recheck both files whenever Play is pressed."""
    if game not in PINS or directory.is_symlink() or directory.parent.is_symlink():
        raise ValueError("Unverified practice model")
    weights, evidence = PINS[game]
    report = _read(directory / "report.json", evidence, limit=4 * 1024 * 1024)
    if (
        not isinstance(report, dict)
        or report.get("game") != game
        or report.get("verdict") != "PASS"
        or report.get("weights_sha256") != weights
    ):
        raise ValueError("This practice model did not pass")
    return _read(directory / "student.json", weights, limit=4 * 1024 * 1024)


class CrafterPreview(PreviewAdapter):
    demo_seed = 19581
    _pending = None  # Never take the pending world of the earlier preview.


class MiniGridPreview(GameAdapter):
    """DoorKey uses the official fully observable board, not the rendered window."""

    game_id = "minigrid"
    demo_seed = 881
    limit = 100

    def __init__(self):
        super().__init__()
        self.env = None
        self.steps = 0
        self.done = self.success = False
        self.outcome = ""

    def reset(self, seed, challenge):
        if seed != self.demo_seed:
            raise ValueError("This private preview has one demonstration world")
        from minigrid.envs import DoorKeyEnv
        from minigrid.wrappers import FullyObsWrapper

        self.stop()
        board = DoorKeyEnv(size=8, render_mode="human", highlight=False)
        board.metadata = dict(board.metadata, render_fps=3)
        self.env = FullyObsWrapper(board)
        self.steps = 0
        self.done = self.success = False
        self.outcome = ""
        self.obs, _ = self.env.reset(seed=seed)
        return self.observe()

    def observe(self):
        return Observation(self.steps, time.monotonic(), self.obs["image"])

    def allowed_actions(self):
        from .doorkey_observation import CONTROLS

        return [ActionSpec("move", -1, len(CONTROLS) - 1, neutral=-1)]

    def step(self, action):
        index = action["move"]
        if self.env is None or self.done or index == -1:
            return
        import pygame

        from .doorkey_observation import CONTROLS

        if index not in range(len(CONTROLS)):
            raise ValueError("Unknown DoorKey action")
        if any(event.type == pygame.QUIT for event in pygame.event.get()):
            self.done, self.outcome = True, "window closed"
            return
        self.obs, reward, terminated, truncated, _ = self.env.step(CONTROLS[int(index)])
        self.steps += 1
        self.success = bool(terminated and reward > 0)
        self.done = bool(terminated or truncated or self.steps >= self.limit)
        if self.done:
            self.outcome = "reached the green square" if self.success else "time up"

    def status(self):
        return dict(
            done=self.done, success=self.success, steps=self.steps, outcome=self.outcome
        )

    def stop(self):
        if self.env is not None:
            self.env.close()
            self.env = None


def _policy(folder, game, adapter, title, limit):
    from .neural_player import Player

    Player(game, checked_model(folder, game))

    def make(_adapter):
        agent = Player(game, checked_model(folder, game))

        def decide(obs):
            return {"move": agent.act(obs.image, obs.info)}

        return decide

    return PlayPolicy(
        policy_id=f"mine:{game}-neural",
        game_id=game,
        title=title,
        source="policy",
        evidence=str(folder / "report.json"),
        adapter_factory=adapter,
        policy_factory=make,
        max_steps=limit,
        notes="Local preview. A neural network chooses each move.",
    )


def register(manager, root):
    for game, adapter, title, limit, required in (
        (
            "crafter",
            CrafterPreview,
            "Crafter · Make a wooden pickaxe",
            MAX_STEPS,
            ("crafter", "pygame"),
        ),
        (
            "minigrid",
            MiniGridPreview,
            "MiniGrid · Unlock the door",
            MiniGridPreview.limit,
            ("minigrid", "gymnasium", "pygame"),
        ),
    ):
        folder = root / FOLDER / game
        if game not in PINS or not folder.is_dir() or not _have(*required):
            continue
        try:
            policy = _policy(folder, game, adapter, title, limit)
        except (OSError, ValueError, ImportError):
            continue
        manager.register(policy)
