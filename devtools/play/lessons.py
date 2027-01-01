"""Turn trusted local play scripts into AutoTeach lessons for discrete controls.

This module never imports a teacher from a manifest. Call it from the game's
own development script. The desktop app does not load downloadable Python.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Optional, Tuple

import numpy as np

from bot_mmorpg.plugins.ai_training import dataset as ds
from bot_mmorpg.plugins.gameplay.adapter import (
    ALLOWED_OFFLINE_GAMES,
    ControlLoop,
    EventRecorder,
    GameAdapter,
    Observation,
    Policy,
)


@dataclass(frozen=True)
class LessonPlan:
    game: str
    challenge: str
    training: Tuple[int, ...]
    reserved: Tuple[int, ...]
    actions: Mapping[str, dict]
    max_steps: int

    def validate(self):
        if self.game not in ALLOWED_OFFLINE_GAMES or not self.challenge:
            raise ValueError("use a reviewed offline game and a named challenge")
        if (
            len(set(self.training)) != len(self.training)
            or len(self.training) < 3
            or not self.reserved
            or set(self.training).intersection(self.reserved)
        ):
            raise ValueError("use unique training worlds and separate reserved worlds")
        if not 1 <= self.max_steps <= ds.MAX_FRAMES_PER_EPISODE:
            raise ValueError("invalid episode budget")
        moves = list(self.actions.values())
        if (
            len(moves) < 2
            or any(not name for name in self.actions)
            or any(not move or move in moves[:i] for i, move in enumerate(moves))
        ):
            raise ValueError("each discrete class needs a distinct action")


def _episode(plan, adapter, teacher, seed, context):
    """Match the image *before* each decision to the action actually applied."""
    frames, labels, readings = [], [], []
    moves = list(plan.actions.values())

    def observe(obs):
        image = np.asarray(obs.image)
        if image.dtype != np.uint8 or image.ndim != 3 or image.shape[-1] != 3:
            raise ValueError("expected an RGB uint8 frame")
        frames.append(image.copy())  # Some simulators reuse a single framebuffer.
        if context is not None:
            values = dict(context(obs))
            if (
                not values
                or (readings and values.keys() != readings[0].keys())
                or any(
                    type(k) is not str
                    or not k
                    or type(v) not in (int, float)
                    or not np.isfinite(v)
                    for k, v in values.items()
                )
            ):
                raise ValueError("use consistent named, finite numeric observations")
            readings.append(values)
        return teacher(obs)

    events = EventRecorder()
    result = ControlLoop(
        adapter, observe, "teacher", events, max_steps=plan.max_steps
    ).run(seed, plan.challenge)
    if result["reason"] not in ("done", "max_steps"):
        raise ValueError(f"interrupted lesson {seed}: {result['reason']}")
    for event in events.events:
        if event["kind"] == "action":
            move = event["data"]["action"]
            if move not in moves:
                raise ValueError(f"unmapped teacher action {move}")
            labels.append(moves.index(move))
    if not labels or len(labels) != len(frames):
        raise ValueError("missing frame or action")
    return (
        np.stack(frames),
        np.asarray(labels, dtype=np.int64),
        result["status"].get("success"),
        readings,
    )


def collect(
    plan: LessonPlan,
    root: Path,
    dataset_id: str,
    make_adapter: Callable[[], GameAdapter],
    make_teacher: Callable[[GameAdapter], Policy],
    *,
    context: Optional[Callable[[Observation], Mapping[str, float]]] = None,
):
    """Record whole episodes, including failed attempts. Reject partial data on training."""
    plan.validate()
    base = Path(root) / "premium/datasets"
    if ds.contained(base, ds.safe_id(dataset_id)).exists():
        raise FileExistsError(dataset_id)
    writer = ds.DatasetWriter(
        base,
        dataset_id,
        purpose=f"Imitate {plan.game} on {plan.challenge}",
        game_id="custom",
        platform_id="steam_pc",
        label_classes=list(plan.actions),
        source=f"Offline policy in {plan.game}",
    )
    for seed in plan.training:
        adapter = make_adapter()
        try:
            if adapter.game_id != plan.game or any(
                adapter.clamp(a) != a for a in plan.actions.values()
            ):
                raise ValueError("action map does not match the game adapter")
            teacher = make_teacher(adapter)
        except Exception:
            adapter.stop()
            raise
        frames, labels, success, readings = _episode(
            plan, adapter, teacher, seed, context
        )
        writer.add_episode(
            f"world-{seed}",
            frames,
            labels,
            provenance="teacher_simulator",
            meta={
                "seed": seed,
                "game": plan.game,
                "challenge": plan.challenge,
                "success": success,
                "actions": dict(plan.actions),
                **({"context": readings} if readings else {}),
            },
        )
    return ds.inspect_dataset(base, dataset_id)


def checked_episodes(plan: LessonPlan, root: Path, dataset_id: str):
    """Check all seeds, label meanings and provenance before splitting worlds."""
    plan.validate()
    base = Path(root) / "premium/datasets"
    manifest = ds.load_manifest(base, dataset_id)
    episodes = manifest["episodes"]
    if (
        manifest["label_schema"]["classes"] != list(plan.actions)
        or [e["meta"]["seed"] for e in episodes] != list(plan.training)
        or any(
            e["provenance"] != "teacher_simulator"
            or e["meta"]["game"] != plan.game
            or e["meta"]["challenge"] != plan.challenge
            or e["meta"]["actions"] != plan.actions
            for e in episodes
        )
    ):
        raise ValueError("incomplete or incompatible lessons")
    return episodes


def train(plan: LessonPlan, root: Path, dataset_id: str, *, seed=42, effort="balanced"):
    """Use the existing offline trainer and gates. A passing classifier still needs play tests."""
    from devtools.sim_games import train_from_sim

    checked_episodes(plan, root, dataset_id)
    return train_from_sim.train(
        root, dataset_id, effort, seed=seed, compact_batches=True
    )


def student(plan: LessonPlan, folder: Path) -> Policy:
    """Map the classifier output back through reviewed local controls for a play test."""
    from bot_mmorpg.plugins.ai_training import evaluation, export

    plan.validate()
    model, manifest = export.load_bundle(folder)
    if manifest["label_schema"]["classes"] != list(plan.actions):
        raise ValueError("student class order does not match the local controller")
    predict = evaluation.model_policy(model)
    moves = list(plan.actions.values())
    shape = tuple(manifest["preprocessing"]["input_shape"])

    def act(obs):
        frame = np.asarray(obs.image)
        if frame.shape != shape or frame.dtype != np.uint8:
            raise ValueError("student needs the same RGB format used for training")
        return dict(moves[predict(frame)])

    return act
