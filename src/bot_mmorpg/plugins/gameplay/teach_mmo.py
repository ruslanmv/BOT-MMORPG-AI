"""Teach it to play, MMORPG: train an "I'm the teacher" MMORPG recording with ``ai_training/mmorpg_trainer.py``.

docs/teach-to-play.md. The PC worker's trainer learns many MMORPG actions at once plus the mouse, from the player's own
recorded play, and tests itself honestly (held-out recordings vs "always do what is usual"; accepted models are
exported and registered in ModelHub as ``testing``, never activated). This module plugs it into the app screen with
the same rule as every AutoTeach run: **training starts only from the exact plan the player approved** (the plan's
sha256 must match the approved hash).
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

EFFORT_EPOCHS = {"quick": 6, "balanced": 15, "thorough": 25}
PLAN_KIND = "mmorpg_imitation.v1"


class PlanError(ValueError):
    pass


def plan_hash(plan: Dict[str, Any]) -> str:
    body = {k: v for k, v in plan.items() if k != "plan_hash"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def make_plan(
    data_root: Path, dataset_id: str, game: str, effort: str = "balanced"
) -> Dict[str, Any]:
    from ..ai_training import dataset as ds
    from ..ai_training.mmorpg_trainer import mmorpg_schema

    root = Path(data_root) / "premium" / "datasets"
    schema = mmorpg_schema(
        root, ds.safe_id(dataset_id)
    )  # TrainerError if not an MMORPG recording
    plan = {
        "kind": PLAN_KIND,
        "dataset_id": dataset_id,
        "game_id": ds.safe_id(
            game.lower().replace(" ", "_")[:40] or "my_game", "game_id"
        ),
        "architecture": "mobilenet_v3",
        "epochs": EFFORT_EPOCHS.get(effort, EFFORT_EPOCHS["balanced"]),
        "effort": effort if effort in EFFORT_EPOCHS else "balanced",
        "batch_size": 32,
        "learning_rate": 1e-3,
        "seed": 0,
        "mouse_weight": 1.0,
        "actions": len(schema["actions"]),
        "gate": "held-out recordings must beat 'always do what is usual' in micro-F1 and macro-F1",
    }
    plan["plan_hash"] = plan_hash(plan)
    return plan


class MmoTrainer:
    """One MMORPG training at a time, in a background thread; ``status()`` is polled by the screen."""

    def __init__(self, data_root: Path, train_fn: Optional[Callable[..., Dict[str, Any]]] = None,
                 export_fn: Optional[Callable[..., Dict[str, Any]]] = None) -> None:  # fmt: skip
        self.data_root = Path(data_root)
        self._train, self._export = train_fn, export_fn
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.state: Dict[str, Any] = {"phase": "idle"}

    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.state)

    def _set(self, **kw) -> None:
        with self._lock:
            self.state.update(kw)

    def start(self, plan: Dict[str, Any], approved_hash: str) -> Dict[str, Any]:
        if self.busy():
            raise RuntimeError("busy: a training is already running")
        if plan.get("kind") != PLAN_KIND:
            raise PlanError("not an MMORPG training plan")
        if (
            not approved_hash
            or approved_hash != plan.get("plan_hash")
            or plan_hash(plan) != approved_hash
        ):
            raise PlanError(
                "the plan changed after you approved it: show the plan again and approve it"
            )
        self.state = {
            "phase": "training",
            "plan_hash": approved_hash,
            "dataset_id": plan["dataset_id"],
            "game_id": plan["game_id"],
        }
        self._thread = threading.Thread(
            target=self._run, args=(dict(plan),), daemon=True
        )
        self._thread.start()
        return self.status()

    def _run(self, plan: Dict[str, Any]) -> None:
        from ..ai_training import export as ex
        from ..ai_training import mmorpg_trainer as mt

        train = self._train or mt.train
        export = self._export or mt.export_candidate
        root = self.data_root / "premium" / "datasets"
        try:
            with ex.deny_network():  # training and the test are fully offline
                res = train(root, plan["dataset_id"], architecture=plan["architecture"], epochs=plan["epochs"],
                            batch_size=plan["batch_size"], learning_rate=plan["learning_rate"], seed=plan["seed"],
                            mouse_weight=plan["mouse_weight"])  # fmt: skip
            out = {"phase": "trained", "accepted": bool(res["gate"]["accepted"]), "reasons": res["gate"]["reasons"],
                   "test": {k: res["test"]["actions"].get(k) for k in ("micro_f1", "macro_f1", "exact_match")},
                   "baseline": {k: res["baseline_test"]["actions"].get(k) for k in ("micro_f1", "macro_f1", "exact_match")},
                   "mouse_mae_xy": (res["test"].get("mouse") or {}).get("mae_xy"),
                   "frames": res.get("frames")}  # fmt: skip
            if res["gate"]["accepted"]:
                bundle = (
                    self.data_root
                    / "premium"
                    / "mmorpg_runs"
                    / f"{plan['dataset_id']}-{time.strftime('%Y%m%d-%H%M%S')}"
                )
                man = export(
                    res,
                    root,
                    plan["dataset_id"],
                    plan["game_id"],
                    bundle,
                    self.data_root,
                )
                out.update(model_id=man.get("model_id"), bundle=str(bundle))
            self._set(**out)
        except Exception as err:  # noqa: BLE001 - shown to the user, never hidden
            self._set(phase="error", error=f"{type(err).__name__}: {err}")
