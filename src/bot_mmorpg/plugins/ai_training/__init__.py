"""Premium AutoTeach (AI Training Studio) plugin.

Few-click flow: choose platform, game, capture source, AI teacher and effort
-> review the typed plan -> approve its hash -> the trusted runner trains,
evaluates, improves within limits and exports an offline candidate to
ModelHub (never activated automatically).

Heavy dependencies (torch) are imported lazily so the sidecar can list the
catalog and propose plans even before the ML runtime is installed.
"""

from .schemas import (
    ARCHITECTURES,
    EFFORT_PRESETS,
    JOB_STATES,
    TASKS,
    TEACHER_ROUTES,
    AutoTeachPlan,
    PlanValidationError,
)

__all__ = [
    "ARCHITECTURES",
    "EFFORT_PRESETS",
    "JOB_STATES",
    "TASKS",
    "TEACHER_ROUTES",
    "AutoTeachPlan",
    "PlanValidationError",
]

PLUGIN_VERSION = "0.1.0"
