"""Typed, validated contracts for Premium AutoTeach.

The server owns trust: every plan is validated here against allowlists and
hard ceilings regardless of what the UI or an AI advisor sent. An approved
plan is identified by ``plan_hash`` (sha256 of its canonical JSON); a job can
start only when the caller presents the same hash it approved.

No pydantic dependency: the core package must import without the
``backend`` extra.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
import uuid
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Optional

# ---------------------------------------------------------------------------
# Effort presets: explicit limits, no unlimited self-improvement.
# ---------------------------------------------------------------------------

EFFORT_PRESETS: dict[str, dict[str, Any]] = {
    # Sizes chosen from measured CPU runs on the CourierGrid simulator (see
    # docs/premium-autoteach-m0-m1-evidence.md). 60 teacher episodes x 4
    # epochs was measured too small: the gate rejected it (0.175 vs 0.100).
    "quick": {
        "label": "Quick",
        "epochs": 6,
        "max_trials": 1,
        "max_improvement_rounds": 1,
        "teacher_episodes": 150,
        "max_wall_time_s": 900,
        "max_storage_mb": 200,
    },
    "balanced": {
        "label": "Balanced",
        "epochs": 6,
        "max_trials": 2,
        "max_improvement_rounds": 2,
        "teacher_episodes": 300,
        "max_wall_time_s": 1800,
        "max_storage_mb": 500,
    },
    "advanced": {
        "label": "Advanced",
        "epochs": 8,
        "max_trials": 3,
        "max_improvement_rounds": 3,
        "teacher_episodes": 500,
        "max_wall_time_s": 3600,
        "max_storage_mb": 2000,
    },
}

# Absolute ceilings: no preset, advisor or edited plan may exceed these.
CEILINGS = {
    "epochs": 30,
    "max_trials": 6,
    "max_improvement_rounds": 5,
    "teacher_episodes": 1000,
    "max_wall_time_s": 4 * 3600,
    "max_storage_mb": 5000,
    "batch_size": 256,
    "max_teacher_requests": 500,
    "max_cost_usd": 0.0,  # spending is not approved: cloud plans must stay at 0
}

# Architectures from the existing models_pytorch registry that the runner may
# build. Small, single-frame models only for M1/M2; always pretrained=False so
# no weights are downloaded.
ARCHITECTURES: tuple[str, ...] = ("mobilenet_v3", "efficientnet_simple")

TEACHER_ROUTES: tuple[str, ...] = (
    "none",
    "planner",
    "ollabridge_local",
    "ollabridge_cloud",
)
MODES: tuple[str, ...] = ("visual_only", "human_demonstration", "simulator_teacher")

# Wizard-selectable tasks. Each is a bounded, offline-evaluable objective.
TASKS: dict[str, dict[str, Any]] = {
    "courier_navigation": {
        "label": "Reach the delivery target (simulator)",
        "modes": ["simulator_teacher"],
    },
    "scene_recognition": {
        "label": "Recognize scenes / HUD state (visual learning)",
        "modes": ["visual_only"],
    },
    "imitate_recorded_play": {
        "label": "Imitate recorded human play (verified telemetry only)",
        "modes": ["human_demonstration"],
    },
}


def task_games(task_id: str) -> list[str]:
    """Games a task is offered for: every game profile whose learning modes include one of the task's modes.
    No list of games per task in code: adding a game profile with the right modes makes the task available."""
    from bot_mmorpg.plugins.platform_bridge.platform_profiles import GAMES

    modes = TASKS[task_id]["modes"]
    return [
        gid for gid, g in GAMES.items()
        if any(m in g.permitted_modes and m not in g.prohibited_modes for m in modes)
    ]  # fmt: skip


for _tid in TASKS:  # shown in the wizard; always worked out from the game profiles
    TASKS[_tid]["game_ids"] = task_games(_tid)


_FLOAT_FIELDS = ("learning_rate", "max_cost_usd", "min_improvement")


class PlanValidationError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


@dataclass
class AutoTeachPlan:
    game_id: str
    platform_id: str
    connector_id: str
    mode: str
    task_id: str
    teacher_route: str
    effort: str
    architecture: str = "mobilenet_v3"
    epochs: int = 6
    batch_size: int = 32
    learning_rate: float = 1e-3
    seed: int = 1234
    max_trials: int = 1
    max_improvement_rounds: int = 1
    teacher_episodes: int = 150
    max_wall_time_s: int = 900
    max_storage_mb: int = 200
    max_teacher_requests: int = 0
    max_cost_usd: float = 0.0
    teacher_model: str = ""
    cloud_consent: bool = False
    # Where training labels come from. "genuine": the dataset/simulator labels
    # (default). "teacher": the gateway vision model labels training frames
    # (AI-inferred, kept apart); validation and the held-out test always use
    # genuine labels, so the gate still measures real performance.
    label_source: str = "genuine"
    # Optional AutoTeach Smart Base to start from (a pinned, verified reference:
    # id, version, weights/manifest SHA-256, revision). None = train from zero,
    # exactly as before; then it is left out of the hash, so older plans keep theirs.
    base_model: Optional[dict] = None
    # Managed dataset id (resolved under the plugin data root, never a path).
    # "" means the job collects its own data (simulator) or uses a fixture.
    dataset_id: str = ""
    # Fractions of *episodes* (not frames) assigned to each split.
    split: dict[str, float] = field(
        default_factory=lambda: {"train": 0.7, "val": 0.15, "test": 0.15}
    )
    # Evaluation gates: candidate must beat baseline by this margin on the
    # independent held-out evaluation, or it is rejected.
    min_improvement: float = 0.10
    eval_episodes: int = 40
    rationale: list[str] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    plan_id: str = field(default_factory=lambda: "plan_" + uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)

    # ---- canonical form / hash ------------------------------------------
    def canonical(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("created_at", None)
        # Omitted at its default so plans that do not use teacher labels keep
        # the hash they had before the field existed.
        if d.get("label_source") == "genuine":
            d.pop("label_source")
        if not d.get("base_model"):
            d.pop("base_model", None)
        return d

    @property
    def plan_hash(self) -> str:
        blob = json.dumps(self.canonical(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["plan_hash"] = self.plan_hash
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AutoTeachPlan:
        if not isinstance(data, dict):
            raise PlanValidationError(["plan must be an object"])
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known - {"plan_hash"})
        if unknown:
            raise PlanValidationError([f"unknown plan fields: {unknown}"])
        values = {k: v for k, v in data.items() if k in known}
        # JSON clients (the launcher's JS) serialize 0.0 as 0. Normalize the
        # declared float fields so the canonical form, and therefore the
        # approval hash, survives a browser round trip.
        for name in _FLOAT_FIELDS:
            v = values.get(name)
            if isinstance(v, int) and not isinstance(v, bool):
                values[name] = float(v)
        sp = values.get("split")
        if isinstance(sp, dict):
            values["split"] = {
                k: float(v) if isinstance(v, int) and not isinstance(v, bool) else v
                for k, v in sp.items()
            }
        try:
            plan = cls(**values)
        except TypeError as e:
            raise PlanValidationError([str(e)]) from e
        return plan

    # ---- validation -------------------------------------------------------
    def validate(self) -> AutoTeachPlan:
        e: list[str] = []
        for name in (
            "game_id",
            "platform_id",
            "connector_id",
            "task_id",
            "teacher_model",
            "plan_id",
            "dataset_id",
        ):
            v = getattr(self, name)
            if (
                not isinstance(v, str)
                or len(v) > 128
                or any(ch in v for ch in "/\\\x00")
            ):
                e.append(f"{name} must be a short string without path separators")
        if self.mode not in MODES:
            e.append(f"mode must be one of {MODES}")
        if self.teacher_route not in TEACHER_ROUTES:
            e.append(f"teacher_route must be one of {TEACHER_ROUTES}")
        if self.effort not in EFFORT_PRESETS:
            e.append(f"effort must be one of {tuple(EFFORT_PRESETS)}")
        if self.architecture not in ARCHITECTURES:
            e.append(f"architecture must be one of {ARCHITECTURES}")
        task = TASKS.get(self.task_id)
        if task is None:
            e.append(f"task_id must be one of {tuple(TASKS)}")
        else:
            if self.game_id not in task_games(self.task_id):
                e.append(f"task {self.task_id} is not offered for game {self.game_id}")
            if self.mode not in task["modes"]:
                e.append(f"task {self.task_id} requires mode in {task['modes']}")

        ints = {
            "epochs": (1, CEILINGS["epochs"]),
            "batch_size": (1, CEILINGS["batch_size"]),
            "max_trials": (1, CEILINGS["max_trials"]),
            "max_improvement_rounds": (0, CEILINGS["max_improvement_rounds"]),
            "teacher_episodes": (0, CEILINGS["teacher_episodes"]),
            "max_wall_time_s": (10, CEILINGS["max_wall_time_s"]),
            "max_storage_mb": (1, CEILINGS["max_storage_mb"]),
            "max_teacher_requests": (0, CEILINGS["max_teacher_requests"]),
            "eval_episodes": (5, 500),
            "seed": (0, 2**31 - 1),
        }
        for name, (lo, hi) in ints.items():
            v = getattr(self, name)
            if not isinstance(v, int) or isinstance(v, bool) or not (lo <= v <= hi):
                e.append(f"{name} must be an int in [{lo}, {hi}]")
        if not _finite(self.learning_rate) or not (1e-6 <= self.learning_rate <= 1e-1):
            e.append("learning_rate must be finite in [1e-6, 1e-1]")
        if not _finite(self.min_improvement) or not (
            0.0 <= self.min_improvement <= 1.0
        ):
            e.append("min_improvement must be in [0, 1]")
        if not _finite(self.max_cost_usd) or self.max_cost_usd < 0:
            e.append("max_cost_usd must be a finite non-negative number")
        elif self.max_cost_usd > CEILINGS["max_cost_usd"]:
            e.append("spending is not approved: max_cost_usd must be 0")

        sp = self.split
        if not isinstance(sp, dict) or set(sp) != {"train", "val", "test"}:
            e.append("split must have exactly train/val/test")
        elif (
            not all(_finite(v) and 0 < v < 1 for v in sp.values())
            or abs(sum(sp.values()) - 1) > 1e-6
        ):
            e.append("split fractions must be in (0,1) and sum to 1")

        # Teacher route rules.
        if self.teacher_route == "planner" and self.mode != "simulator_teacher":
            e.append("planner teacher is only available inside the research simulator")
        if self.mode == "simulator_teacher" and self.teacher_route not in ("planner",):
            e.append("simulator_teacher mode uses the planner teacher in M1/M2")
        if self.teacher_route == "ollabridge_cloud" and not self.cloud_consent:
            e.append("cloud teacher requires explicit cloud_consent")
        if (
            self.teacher_route.startswith("ollabridge")
            and self.max_teacher_requests < 1
        ):
            e.append("gateway teacher requires max_teacher_requests >= 1")
        if self.teacher_route.startswith("ollabridge") and not self.teacher_model:
            e.append(
                "gateway teacher requires an explicit teacher_model (no implicit default)"
            )
        if (
            not self.teacher_route.startswith("ollabridge")
            and self.max_teacher_requests
        ):
            e.append("max_teacher_requests must be 0 without a gateway teacher")
        if self.base_model is not None:
            from .smartbase.schemas import validate_ref

            e.extend(validate_ref(self.base_model, self.architecture))
        if self.label_source not in ("genuine", "teacher"):
            e.append("label_source must be 'genuine' or 'teacher'")
        if self.label_source == "teacher":
            if self.mode != "visual_only":
                e.append("teacher labels are only for visual learning")
            if not self.teacher_route.startswith("ollabridge"):
                e.append("teacher labels need an OllaBridge teacher")
            if self.platform_id != "research_sim" and not self.dataset_id:
                e.append(
                    "outside the research simulator, teacher labels need a dataset collected "
                    "for labeling, with your own labels to score the student"
                )

        for name in ("rationale", "caveats"):
            v = getattr(self, name)
            if (
                not isinstance(v, list)
                or len(v) > 20
                or not all(isinstance(s, str) and len(s) <= 400 for s in v)
            ):
                e.append(f"{name} must be a list of at most 20 short strings")
        if (
            self.mode in ("visual_only", "human_demonstration")
            and not self.dataset_id
            and self.platform_id != "research_sim"
        ):
            e.append("visual/human-demonstration plans need an approved dataset_id")
        if self.dataset_id.startswith(".") or ".." in self.dataset_id:
            e.append("dataset_id must not reference parent or hidden directories")
        if e:
            raise PlanValidationError(e)
        return self


# ---------------------------------------------------------------------------
# Job state machine
# ---------------------------------------------------------------------------

JOB_STATES = (
    "queued",
    "preflight",
    "collecting",
    "training",
    "evaluating",
    "improving",
    "exporting",
    "review_ready",
    "rejected",
    "failed",
    "cancelled",
    "blocked",
)
TERMINAL_STATES = frozenset(
    {"review_ready", "rejected", "failed", "cancelled", "blocked"}
)

_ALLOWED: dict[str, frozenset] = {
    "queued": frozenset({"preflight"}),
    "preflight": frozenset({"collecting", "training"}),
    "collecting": frozenset({"training"}),
    "training": frozenset({"evaluating"}),
    "evaluating": frozenset({"improving", "exporting", "rejected"}),
    "improving": frozenset({"training", "collecting", "evaluating"}),
    "exporting": frozenset({"review_ready"}),
}


def can_transition(src: str, dst: str) -> bool:
    if src in TERMINAL_STATES:
        return False
    if dst in ("failed", "cancelled", "blocked"):
        return True
    return dst in _ALLOWED.get(src, frozenset())
