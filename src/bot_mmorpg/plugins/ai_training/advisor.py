"""Training advisors: deterministic (default, no AI) and gateway-backed.

The advisor only *proposes*. Its output is merged through an allowlist and
the plan is then validated by :meth:`AutoTeachPlan.validate`. No advisor can
introduce commands, paths, downloads, new architectures or budgets above the
selected effort preset.
"""

from __future__ import annotations

import os
from typing import Any

from ..platform_bridge.session_policy import decide_session
from .gateway import GatewayError, OllaBridgeClient, extract_json
from .schemas import ARCHITECTURES, EFFORT_PRESETS, AutoTeachPlan, PlanValidationError

# Fields an advisor may tune, with (min, max) bounds applied *after* the
# effort preset's own limit.
TUNABLE = {
    "learning_rate": (1e-5, 1e-2),
    "batch_size": (8, 128),
    "epochs": (1, None),  # upper bound = effort preset
    "architecture": None,  # must be in ARCHITECTURES
}


def hardware_report() -> dict[str, Any]:
    info: dict[str, Any] = {
        "cpu_count": os.cpu_count() or 1,
        "cuda": False,
        "torch": None,
    }
    try:
        import torch

        info["torch"] = torch.__version__
        info["cuda"] = bool(torch.cuda.is_available())
    except Exception as e:  # noqa: BLE001 -- torch missing/broken: report, don't fail
        info["torch_error"] = f"{type(e).__name__}: {e}"
    return info


def propose_plan(
    selection: dict[str, Any], hardware: dict[str, Any] | None = None
) -> AutoTeachPlan:
    """Deterministic plan from wizard selections. Raises PlanValidationError."""
    hw = hardware or hardware_report()
    effort = selection.get("effort", "quick")
    preset = EFFORT_PRESETS.get(effort)
    if preset is None:
        raise PlanValidationError([f"unknown effort {effort!r}"])
    teacher = selection.get("teacher_route", "none")
    mode = selection.get("mode", "visual_only")
    rationale: list[str] = [
        (
            f"Effort '{preset['label']}': at most {preset['epochs']} epochs per round, "
            f"{preset['max_improvement_rounds']} improvement round(s), {preset['max_wall_time_s']} s wall time."
        ),
        "Architecture mobilenet_v3 (existing registry, ~2M params) without pretrained download.",
        "Whole episodes are split into train/val/test before training; test is used once.",
    ]
    caveats: list[str] = [
        "Estimates are not measurements; actual results are reported after the run.",
        "A candidate is registered for review only; it is never activated automatically.",
    ]
    if not hw.get("cuda"):
        rationale.append("No CUDA device detected: CPU training with small batches.")
    if mode == "simulator_teacher":
        rationale.append(
            "Teacher: shortest-path planner reading the simulator's documented state API."
        )
    if teacher == "ollabridge_cloud":
        caveats.append(
            "Cloud teacher uploads approved frames only; spending is capped at $0."
        )

    plan = AutoTeachPlan(
        game_id=str(selection.get("game_id", "")),
        platform_id=str(selection.get("platform_id", "")),
        connector_id=str(selection.get("connector_id", "")),
        mode=str(mode),
        task_id=str(selection.get("task_id", "")),
        teacher_route=str(teacher),
        effort=effort,
        architecture="mobilenet_v3",
        epochs=int(preset["epochs"]),
        batch_size=32 if not hw.get("cuda") else 64,
        learning_rate=1e-3,
        seed=int(selection.get("seed", 1234)),
        max_trials=int(preset["max_trials"]),
        max_improvement_rounds=int(preset["max_improvement_rounds"]),
        teacher_episodes=int(preset["teacher_episodes"])
        if mode == "simulator_teacher"
        else 0,
        max_wall_time_s=int(preset["max_wall_time_s"]),
        max_storage_mb=int(preset["max_storage_mb"]),
        max_teacher_requests=int(selection.get("max_teacher_requests", 0))
        if str(teacher).startswith("ollabridge")
        else 0,
        teacher_model=str(selection.get("teacher_model", "")),
        cloud_consent=bool(selection.get("cloud_consent", False)),
        label_source=str(selection.get("label_source", "genuine") or "genuine"),
        dataset_id=str(selection.get("dataset_id", "")),
        rationale=rationale,
        caveats=caveats,
    )
    plan.validate()
    decision = decide_session(
        plan.game_id, plan.platform_id, plan.connector_id, plan.mode
    )
    if not decision.allowed and not _only_needs_preflight(decision.reasons):
        raise PlanValidationError(decision.reasons)
    return plan


def _only_needs_preflight(reasons: list[str]) -> bool:
    return bool(reasons) and all("run preflight" in r for r in reasons)


def apply_advice(plan: AutoTeachPlan, advice: dict[str, Any]) -> dict[str, Any]:
    """Merge untrusted advice through the allowlist. Returns an audit record
    of accepted and ignored keys. Mutates ``plan`` only for accepted keys."""
    accepted: dict[str, Any] = {}
    ignored: list[str] = []
    preset = EFFORT_PRESETS[plan.effort]
    if not isinstance(advice, dict):
        return {"accepted": {}, "ignored": ["<non-object advice>"]}
    for key, value in advice.items():
        if key not in TUNABLE:
            ignored.append(str(key)[:64])
            continue
        if key == "architecture":
            if value in ARCHITECTURES:
                accepted[key] = value
            else:
                ignored.append(key)
            continue
        lo, hi = TUNABLE[key]
        if key == "epochs":
            hi = preset["epochs"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            ignored.append(key)
            continue
        v = min(max(value, lo), hi)
        accepted[key] = int(v) if key in ("epochs", "batch_size") else float(v)
    for k, v in accepted.items():
        setattr(plan, k, v)
    plan.validate()
    return {"accepted": accepted, "ignored": ignored}


def gateway_advice(
    client: OllaBridgeClient, dataset_report: dict[str, Any], plan: AutoTeachPlan
) -> dict[str, Any]:
    """Ask a gateway model for bounded hyperparameter suggestions.

    Sends aggregate metadata only (no frames). Any failure leaves the
    deterministic plan untouched; there is no silent fallback to another
    provider.
    """
    summary = {
        k: dataset_report.get(k)
        for k in (
            "episodes",
            "frames",
            "labeled_frames",
            "missing_labels",
            "class_counts",
            "frame_shape",
        )
    }
    prompt = (
        "You advise a bounded offline training run. Reply ONLY with a JSON object that may contain "
        f"learning_rate (float), batch_size (int), epochs (int <= {EFFORT_PRESETS[plan.effort]['epochs']}), "
        f"architecture (one of {list(ARCHITECTURES)}). Dataset summary: " + str(summary)
    )
    try:
        reply = client.chat([{"role": "user", "content": prompt}], max_tokens=150)
    except GatewayError as e:
        return {"accepted": {}, "ignored": [], "error": str(e)}
    obj = extract_json(reply)
    if obj is None:
        return {
            "accepted": {},
            "ignored": [],
            "error": "advisor reply had no JSON object",
        }
    try:
        return apply_advice(plan, obj)
    except PlanValidationError as e:
        return {"accepted": {}, "ignored": list(obj), "error": str(e)}
