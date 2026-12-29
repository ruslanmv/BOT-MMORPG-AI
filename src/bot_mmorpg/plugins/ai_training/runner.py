"""Trusted AutoTeach job runner.

Pipeline (each phase is a job state; see ``schemas.JOB_STATES``)::

    queued -> preflight -> collecting -> training -> evaluating
           -> [improving -> collecting -> training -> evaluating]*  (bounded)
           -> exporting -> review_ready        (gates passed)
           -> rejected                         (gates failed; previous model kept)
    any    -> failed | cancelled | blocked

Training reuses the existing PyTorch trainer functions
(``train_model.train_epoch`` / ``train_model.validate``) and the existing model
registry (``models_pytorch.get_model``). Nothing here sends input to a real
game; the only environment that executes actions is the in-process research
simulator.

Trust boundary: the runner accepts only a validated :class:`AutoTeachPlan`
whose hash matches the hash the user approved. It never runs shell commands,
downloads weights (``pretrained=False``) or reads paths outside its data root.
"""

from __future__ import annotations

import builtins
import copy
import json
import os
import shutil
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

from ..platform_bridge import simulator as simmod
from ..platform_bridge.capabilities import Capability
from ..platform_bridge.platform_profiles import get_connector
from ..platform_bridge.session_policy import decide_session
from . import dataset as ds
from . import evaluation as ev
from . import export as ex
from .schemas import TERMINAL_STATES, AutoTeachPlan, PlanValidationError, can_transition

COURIER_CLASSES = list(simmod.ACTIONS)
SCENE_CLASSES = ["goal_up", "goal_down", "goal_left", "goal_right"]
# What a vision teacher is told about the research-simulator frames.
SCENE_TEACHER_CONTEXT = (
    "Top-down grid game. The BLUE square is the player, the GREEN square is the "
    "goal, grey squares are walls, the background is black. Up means towards the "
    "top of the image."
)
SCENE_TEACHER_HELP = {
    "goal_up": "the green goal is mostly above the blue player",
    "goal_down": "the green goal is mostly below the blue player",
    "goal_left": "the green goal is mostly to the left of the blue player",
    "goal_right": "the green goal is mostly to the right of the blue player",
}
TEACHER_MAX_CONSECUTIVE_FAILURES = 5
# Pause after a failed teacher request, growing with each failure in a row, so a
# brief provider outage (free tiers) does not end labeling early.
TEACHER_BACKOFF_S = 1.5


class Cancelled(Exception):
    pass


class WallTimeExceeded(Exception):
    pass


class Blocked(Exception):
    pass


class ApprovalError(PermissionError):
    pass


class BusyError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Job record
# ---------------------------------------------------------------------------


@dataclass
class JobRecord:
    job_id: str
    plan: dict[str, Any]
    plan_hash: str
    state: str = "queued"
    history: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    progress: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "plan_hash": self.plan_hash,
            "plan": self.plan,
            "state": self.state,
            "terminal": self.state in TERMINAL_STATES,
            "history": list(self.history),
            "metrics": self.metrics,
            "artifacts": self.artifacts,
            "reason": self.reason,
            "progress": self.progress,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
        }


class JobContext:
    def __init__(self, deadline: float):
        self.cancel_event = threading.Event()
        self.deadline = deadline

    def check(self) -> None:
        if self.cancel_event.is_set():
            raise Cancelled()
        if time.monotonic() > self.deadline:
            raise WallTimeExceeded()


class CancellableLoader:
    """Wraps a DataLoader so cancellation/timeout is honored per batch while
    still looking like a DataLoader to ``train_epoch`` (len, batch_size)."""

    def __init__(self, loader, ctx: JobContext):
        self.loader = loader
        self.ctx = ctx
        self.batch_size = loader.batch_size

    def __len__(self) -> int:
        return len(self.loader)

    def __iter__(self):
        for batch in self.loader:
            self.ctx.check()
            yield batch


def recalibrate_batchnorm(model, loader) -> None:
    """Re-estimate BatchNorm running statistics with a no-grad pass.

    M1 finding: torchvision MobileNetV3 uses BN momentum 0.01, so after a
    short from-scratch run the running stats are still near init and eval-mode
    predictions collapse to one class (measured: 89% train-mode accuracy vs
    25% eval-mode on the same frames). A cumulative pass fixes this.
    """
    import torch

    bns = [
        m
        for m in model.modules()
        if isinstance(m, torch.nn.modules.batchnorm._BatchNorm)
    ]
    if not bns:
        return
    saved = [b.momentum for b in bns]
    for b in bns:
        b.reset_running_stats()
        b.momentum = None
    model.train()
    with torch.no_grad():
        for x, _y in loader:
            model(x)
    for b, mom in zip(bns, saved):
        b.momentum = mom
    model.eval()


# ---------------------------------------------------------------------------
# Lineage (accepted versions, rollback)
# ---------------------------------------------------------------------------


class Lineage:
    def __init__(self, root: Path, game_id: str, task_id: str):
        self.path = ds.contained(
            root, "lineage", f"{ds.safe_id(game_id)}__{ds.safe_id(task_id)}.json"
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> dict[str, Any]:
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return {"accepted": [], "rejected": [], "current": None, "events": []}

    def _save(self, data: dict[str, Any]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def current(self) -> dict[str, Any] | None:
        d = self.load()
        return next((a for a in d["accepted"] if a["model_id"] == d["current"]), None)

    def accept(self, entry: dict[str, Any]) -> None:
        d = self.load()
        d["accepted"].append(entry)
        d["current"] = entry["model_id"]
        d["events"].append(
            {"t": time.time(), "event": "accepted", "model_id": entry["model_id"]}
        )
        self._save(d)

    def reject(self, entry: dict[str, Any]) -> None:
        d = self.load()
        d["rejected"].append(entry)
        d["events"].append(
            {"t": time.time(), "event": "rejected", "job_id": entry.get("job_id")}
        )
        self._save(d)

    def rollback(self) -> dict[str, Any]:
        """Make the previous accepted version current. Nothing is deleted."""
        d = self.load()
        ids = [a["model_id"] for a in d["accepted"]]
        if d["current"] not in ids or ids.index(d["current"]) == 0:
            raise ValueError("no earlier accepted version to roll back to")
        prev = ids[ids.index(d["current"]) - 1]
        d["events"].append(
            {"t": time.time(), "event": "rollback", "from": d["current"], "to": prev}
        )
        d["current"] = prev
        self._save(d)
        return d


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------


@dataclass
class SplitScores:
    candidate: dict[str, Any]
    previous: dict[str, Any] | None
    labels: np.ndarray
    parity_sample: np.ndarray


class AutoTeachManager:
    def __init__(
        self,
        data_root: Path,
        *,
        sim_factory: Callable[[], Any] = simmod.CourierGrid,
        gateway_factory: Callable[[AutoTeachPlan], Any] | None = None,
        register_root: Path | None = None,
        compact_batches: bool = False,
    ) -> None:
        self.data_root = Path(data_root)
        self.root = self.data_root / "premium"
        for sub in ("jobs", "runs", "datasets", "lineage"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.register_root = Path(register_root) if register_root else self.data_root
        self.compact_batches = compact_batches
        self.sim_factory = sim_factory
        self.gateway_factory = gateway_factory
        self._jobs: dict[str, JobRecord] = {}
        self._ctx: dict[str, JobContext] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._gateway_clients: dict[str, Any] = {}
        self._lock = threading.RLock()
        self.load_errors: list[str] = []
        self._load_persisted()

    # ---- persistence ----------------------------------------------------
    def _load_persisted(self) -> None:
        for p in sorted((self.root / "jobs").glob("job_*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                rec = JobRecord(
                    job_id=d["job_id"],
                    plan=d["plan"],
                    plan_hash=d["plan_hash"],
                    state=d["state"],
                    history=d.get("history", []),
                    metrics=d.get("metrics", {}),
                    artifacts=d.get("artifacts", {}),
                    reason=d.get("reason", ""),
                    created_at=d.get("created_at", 0.0),
                    finished_at=d.get("finished_at"),
                )
                if rec.state not in TERMINAL_STATES:
                    # The process ended mid-run. Never resume silently.
                    rec.state = "failed"
                    rec.reason = "interrupted (app restarted); start again from the approved plan"
                    rec.finished_at = time.time()
                self._jobs[rec.job_id] = rec
                self._persist(rec)
            except Exception as e:  # noqa: BLE001 -- a corrupt record must not block startup
                self.load_errors.append(f"{p.name}: {type(e).__name__}: {e}")

    def _persist(self, rec: JobRecord) -> None:
        p = self.root / "jobs" / f"{rec.job_id}.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(rec.to_dict(), indent=2, sort_keys=True, default=str),
            encoding="utf-8",
        )
        os.replace(tmp, p)

    def _set(self, rec: JobRecord, state: str, note: str = "") -> None:
        with self._lock:
            if not can_transition(rec.state, state):
                raise RuntimeError(f"illegal transition {rec.state} -> {state}")
            rec.state = state
            rec.history.append({"state": state, "t": time.time(), "note": note})
            if state in TERMINAL_STATES:
                rec.finished_at = time.time()
                if note:
                    rec.reason = note
            self._persist(rec)

    def _progress(self, rec: JobRecord, **kw) -> None:
        with self._lock:
            rec.progress.update(kw)
            self._persist(rec)

    # ---- public API -----------------------------------------------------
    def start(
        self, plan_data: dict[str, Any], approved_hash: str, *, run_async: bool = True
    ) -> JobRecord:
        plan = AutoTeachPlan.from_dict(plan_data).validate()
        if not approved_hash or approved_hash != plan.plan_hash:
            raise ApprovalError(
                "plan changed after approval (hash mismatch); review and approve again"
            )
        with self._lock:
            for rec in self._jobs.values():
                if rec.state not in TERMINAL_STATES:
                    if rec.plan_hash == plan.plan_hash:
                        return rec  # idempotent start
                    raise BusyError(
                        f"job {rec.job_id} is still running; cancel it first"
                    )
            rec = JobRecord(
                job_id="job_" + uuid.uuid4().hex[:12],
                plan=plan.to_dict(),
                plan_hash=plan.plan_hash,
            )
            rec.history.append(
                {"state": "queued", "t": time.time(), "note": "approved plan accepted"}
            )
            self._jobs[rec.job_id] = rec
            ctx = JobContext(deadline=time.monotonic() + plan.max_wall_time_s)
            self._ctx[rec.job_id] = ctx
            self._persist(rec)
        if run_async:
            t = threading.Thread(
                target=self._run, args=(rec, plan, ctx), daemon=True, name=rec.job_id
            )
            self._threads[rec.job_id] = t
            t.start()
        else:
            self._run(rec, plan, ctx)
        return rec

    def get(self, job_id: str) -> JobRecord | None:
        return self._jobs.get(job_id)

    def list(self) -> builtins.list[JobRecord]:
        return sorted(self._jobs.values(), key=lambda r: r.created_at, reverse=True)

    def cancel(self, job_id: str, wait: float = 0.0) -> JobRecord | None:
        rec = self._jobs.get(job_id)
        if rec is None:
            return None
        ctx = self._ctx.get(job_id)
        if ctx is not None:
            ctx.cancel_event.set()
        t = self._threads.get(job_id)
        if wait and t is not None:
            t.join(wait)
        return rec

    def wait(self, job_id: str, timeout: float | None = None) -> JobRecord:
        t = self._threads.get(job_id)
        if t is not None:
            t.join(timeout)
        return self._jobs[job_id]

    def lineage(self, game_id: str, task_id: str) -> Lineage:
        return Lineage(self.root, game_id, task_id)

    # ---- pipeline -------------------------------------------------------
    def _run(self, rec: JobRecord, plan: AutoTeachPlan, ctx: JobContext) -> None:
        run_dir = ds.contained(self.root, "runs", rec.job_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        try:
            self._set(rec, "preflight")
            self._preflight(rec, plan)
            ctx.check()
            if plan.mode == "simulator_teacher":
                self._run_simulator_teacher(rec, plan, ctx, run_dir)
            else:
                self._run_visual(rec, plan, ctx, run_dir)
        except Cancelled:
            self._set(
                rec,
                "cancelled",
                "cancelled by user; resources released, nothing registered",
            )
        except WallTimeExceeded:
            self._set(
                rec,
                "failed",
                f"wall-time limit {plan.max_wall_time_s}s reached; partial run not registered",
            )
        except Blocked as e:
            self._set(rec, "blocked", str(e))
        except Exception as e:  # noqa: BLE001
            rec.artifacts["error_trace"] = traceback.format_exc()[-4000:]
            self._set(rec, "failed", f"{type(e).__name__}: {e}")
        finally:
            self._ctx.pop(rec.job_id, None)
            self._gateway_clients.pop(rec.job_id, None)

    def _preflight(self, rec: JobRecord, plan: AutoTeachPlan) -> None:
        conn = get_connector(plan.connector_id)
        if conn is None:
            raise Blocked(f"unknown connector {plan.connector_id}")
        record = conn.capabilities
        checks: dict[str, Any] = {}
        if conn.source_kind == "simulator":
            probe = simmod.probe(self.sim_factory())
            checks["simulator_probe"] = probe
            if not probe["ok"]:
                raise Blocked("simulator probe failed")
            for cap in (
                Capability.VIDEO,
                Capability.OBSERVATION_PERMITTED,
                Capability.SIMULATOR_INTERACTION,
            ):
                record = record.with_verified(
                    cap, "in-process probe: reset/step/render/determinism"
                )
        decision = decide_session(
            plan.game_id, plan.platform_id, plan.connector_id, plan.mode, record
        )
        checks["session"] = decision.to_dict()
        try:
            import torch

            checks["torch"] = torch.__version__
        except ImportError as e:
            raise Blocked(
                "PyTorch is not installed; install the ML runtime first"
            ) from e
        if plan.teacher_route.startswith("ollabridge"):
            if self.gateway_factory is None:
                raise Blocked("no OllaBridge gateway configured")
            client = self.gateway_factory(plan)
            pre = client.preflight()
            checks["gateway"] = pre.to_dict()
            if not pre.ok:
                raise Blocked("gateway preflight failed: " + "; ".join(pre.blockers))
            self._gateway_clients[rec.job_id] = (
                client  # in memory only, never persisted
            )
        rec.metrics["preflight"] = checks
        self._persist(rec)
        if not decision.allowed:
            raise Blocked("; ".join(decision.reasons))

    # ---- simulator teacher -> student -------------------------------------
    def _teacher_episode(
        self, sim, seed: int, policy=None
    ) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        """Teacher labels every visited state; ``policy`` (student) executes
        if given, otherwise the teacher's action is the one applied."""
        obs = sim.reset(seed)
        frames, labels = [], []
        info: dict[str, Any] = {"reached_goal": False}
        while not sim.done:
            label = simmod.oracle_action(sim.state())
            frames.append(obs)
            labels.append(label)
            obs, _r, _d, info = sim.step(label if policy is None else policy(obs))
        return (
            np.stack(frames),
            np.asarray(labels, np.int64),
            {"seed": seed, "reached_goal": bool(info["reached_goal"])},
        )

    def _storage_check(
        self, plan: AutoTeachPlan, run_dir: Path, dataset_dir: Path
    ) -> None:
        used = ex.bundle_size_mb(run_dir) + ex.bundle_size_mb(dataset_dir)
        if used > plan.max_storage_mb:
            raise Blocked(
                f"storage limit reached ({used:.1f} MB > {plan.max_storage_mb} MB)"
            )

    def _run_simulator_teacher(self, rec, plan, ctx, run_dir) -> None:
        dataset_id = f"{rec.job_id}-courier"
        writer = ds.DatasetWriter(
            self.root / "datasets",
            dataset_id,
            purpose="AutoTeach simulator teacher demonstrations (research)",
            game_id=plan.game_id,
            platform_id=plan.platform_id,
            label_classes=COURIER_CLASSES,
            source="CourierGrid in-process simulator",
        )
        sim = self.sim_factory()

        def collect(seed_list, policy=None, tag="teacher"):
            for i, s in enumerate(seed_list):
                ctx.check()
                frames, labels, meta = self._teacher_episode(sim, s, policy)
                meta["policy_executed"] = "teacher" if policy is None else "student"
                writer.add_episode(
                    f"{tag}-{s}",
                    frames,
                    labels,
                    provenance="teacher_simulator",
                    meta=meta,
                )
                self._progress(
                    rec, phase_detail=f"{tag} episode {i + 1}/{len(seed_list)}"
                )
            self._storage_check(plan, run_dir, writer.dir)

        self._set(rec, "collecting", f"{plan.teacher_episodes} teacher episodes")
        collect(ev.seeds("teacher", plan.teacher_episodes))

        model = None
        best_state, best_val, rounds = None, -1.0, []
        improve_offset = 0
        for rnd in range(plan.max_improvement_rounds + 1):
            if rnd > 0:
                self._set(
                    rec,
                    "improving",
                    f"round {rnd}: student acts, teacher labels visited states",
                )
                self._set(rec, "collecting", f"round {rnd} on-policy episodes")
                n = max(1, plan.teacher_episodes // 2)
                collect(
                    ev.seeds("improve", n, improve_offset),
                    policy=ev.model_policy(model),
                    tag=f"r{rnd}",
                )
                improve_offset += n
            self._set(rec, "training", f"round {rnd}")
            model, train_info = self._train(
                rec,
                plan,
                ctx,
                self._droot(dataset_id),
                dataset_id,
                len(COURIER_CLASSES),
                model,
            )
            self._set(rec, "evaluating", f"round {rnd} on validation seeds")
            val = ev.rollout_eval(
                ev.model_policy(model),
                ev.seeds("val", plan.eval_episodes),
                self.sim_factory,
                ctx.check,
            )
            rounds.append({"round": rnd, "val_rollout": val, **train_info})
            self._progress(rec, rounds=rounds)
            if val["success_rate"] > best_val:
                best_val, best_state = (
                    val["success_rate"],
                    copy.deepcopy(model.state_dict()),
                )
            elif best_state is not None:
                # No evidence of improvement: restore the best round and stop
                # spending budget (bounded improvement, roadmap rule).
                model.load_state_dict(best_state)
                rec.metrics["stopped_early"] = (
                    f"round {rnd} did not improve validation success"
                )
                break
            if best_val >= 0.999:
                break
        model.load_state_dict(best_state)
        rec.metrics["rounds"] = rounds

        # Final independent test: evaluated once, teacher disconnected.
        test_seeds = ev.seeds("test", plan.eval_episodes)
        cand = ev.rollout_eval(
            ev.model_policy(model), test_seeds, self.sim_factory, ctx.check
        )
        base = ev.rollout_eval(
            ev.random_policy(len(COURIER_CLASSES), plan.seed),
            test_seeds,
            self.sim_factory,
        )
        pmodel = self._previous_model(plan)
        prev = None
        if pmodel is not None:
            prev = ev.rollout_eval(
                ev.model_policy(pmodel), test_seeds, self.sim_factory, ctx.check
            )
        offline = self._score_split(
            plan, dataset_id, model, len(COURIER_CLASSES), "test", ctx
        )
        rec.metrics["test"] = {
            "metric": "rollout_success_rate (student alone, held-out seeds)",
            "candidate": cand,
            "baseline_random": base,
            "previous_accepted": prev,
            "frame_level_test_split": offline.candidate,
            "teacher_note": "teacher is the shortest-path planner; not evaluated as a competitor",
        }
        g = ev.gate(
            cand["success_rate"],
            base["success_rate"],
            plan.min_improvement,
            prev["success_rate"] if prev else None,
        )
        rec.metrics["gate"] = g
        self._finish(rec, plan, model, g, dataset_id, run_dir, offline.parity_sample)

    # ---- visual-only (scene recognition) ------------------------------------
    def _make_scene_fixture(self, rec, plan, ctx) -> str:
        """Synthetic fixture: simulator frames labeled from documented state
        (direction of goal relative to agent). Genuine labels, no AI."""
        dataset_id = f"{rec.job_id}-scenes"
        writer = ds.DatasetWriter(
            self.root / "datasets",
            dataset_id,
            purpose="Synthetic visual-learning fixture (offline)",
            game_id=plan.game_id,
            platform_id=plan.platform_id,
            label_classes=SCENE_CLASSES,
            source="CourierGrid render + state labels",
        )
        sim = self.sim_factory()
        rng = np.random.default_rng(plan.seed)
        n_eps = max(12, min(60, plan.max_storage_mb // 4))
        for e in range(n_eps):
            ctx.check()
            frames, labels = [], []
            for k in range(12):
                sim.reset(int(e * 100 + k))
                for _ in range(int(rng.integers(0, 3))):
                    if not sim.done:
                        sim.step(int(rng.integers(0, 5)))
                st = sim.state()
                dr, dc = st["goal"][0] - st["agent"][0], st["goal"][1] - st["agent"][1]
                lab = (
                    (0 if dr < 0 else 1) if abs(dr) >= abs(dc) else (2 if dc < 0 else 3)
                )
                frames.append(sim.render())
                labels.append(lab)
            writer.add_episode(
                f"scene-{e}",
                np.stack(frames),
                np.asarray(labels),
                provenance="simulator_state",
            )
        return dataset_id

    def _run_visual(self, rec, plan, ctx, run_dir) -> None:
        self._set(rec, "collecting", "dataset")
        if plan.dataset_id:
            dataset_id = ds.safe_id(plan.dataset_id, "dataset_id")
        elif plan.platform_id == "research_sim":
            dataset_id = self._make_scene_fixture(rec, plan, ctx)
        else:
            raise Blocked("no approved dataset for visual learning")
        report = ds.inspect_dataset(self._droot(dataset_id), dataset_id)
        rec.metrics["dataset_report"] = report
        if not report["ok"]:
            raise Blocked("dataset failed inspection: " + "; ".join(report["issues"]))
        classes = ds.load_manifest(self._droot(dataset_id), dataset_id)["label_schema"][
            "classes"
        ]
        client = self._gateway_clients.get(rec.job_id)
        if client is not None:
            from .advisor import gateway_advice

            rec.metrics["advisor"] = gateway_advice(client, report, plan)
        teacher_train = None
        if plan.label_source == "teacher" and plan.platform_id != "research_sim":
            if client is None:
                raise Blocked("teacher labels need a working OllaBridge teacher")
            self._run_visual_real(rec, plan, ctx, run_dir, dataset_id, classes, client)
            return
        if plan.label_source == "teacher":
            if client is None:
                raise Blocked("teacher labels need a working OllaBridge teacher")
            teacher_train = self._teacher_label(
                rec, plan, ctx, client, dataset_id, classes, run_dir
            )

        # Bounded trials: learning-rate variants, selected on validation only.
        lr_variants = [
            plan.learning_rate,
            plan.learning_rate * 0.3,
            plan.learning_rate * 3.0,
        ][: plan.max_trials]
        best = None
        trials = []
        for i, lr in enumerate(lr_variants):
            if i > 0:
                self._set(
                    rec, "improving", f"trial {i + 1}/{len(lr_variants)} lr={lr:g}"
                )
            self._set(rec, "training", f"trial {i + 1}")
            trial_plan = copy.copy(plan)
            trial_plan.learning_rate = float(min(max(lr, 1e-6), 1e-1))
            model, info = self._train(
                rec,
                trial_plan,
                ctx,
                self._droot(dataset_id),
                dataset_id,
                len(classes),
                None,
                train_arrays=teacher_train,
            )
            self._set(rec, "evaluating", f"trial {i + 1} on validation episodes")
            val = self._score_split(
                plan, dataset_id, model, len(classes), "val", ctx
            ).candidate
            trials.append(
                {
                    "trial": i + 1,
                    "learning_rate": trial_plan.learning_rate,
                    "val": val,
                    **info,
                }
            )
            self._progress(rec, trials=trials)
            if best is None or val["macro_f1"] > best[0]:
                best = (val["macro_f1"], model, trial_plan.learning_rate)
        rec.metrics["trials"] = trials
        model = best[1]
        scores = self._score_split(
            plan,
            dataset_id,
            model,
            len(classes),
            "test",
            ctx,
            self._previous_model(plan),
        )
        test, prev, test_labels = scores.candidate, scores.previous, scores.labels
        majority = int(np.bincount(test_labels).argmax())
        base = ev.macro_f1(
            test_labels, np.full_like(test_labels, majority), len(classes)
        )
        rec.metrics["test"] = {
            "metric": "macro_f1 on held-out test episodes",
            "candidate": test,
            "baseline_majority": base,
            "previous_accepted": prev,
        }
        g = ev.gate(
            test["macro_f1"],
            base["macro_f1"],
            plan.min_improvement,
            prev["macro_f1"] if prev else None,
        )
        rec.metrics["gate"] = g
        self._finish(rec, plan, model, g, dataset_id, run_dir, scores.parity_sample)

    # ---- shared pieces --------------------------------------------------------
    # ---- vision teacher labels (simulator first) ---------------------------
    def _ai_label(
        self, rec, plan, ctx, client, frames, classes, budget, genuine=None, sim=False
    ):
        """Core of the vision teacher: label up to ``budget`` frames, sampled
        reproducibly. Only answers naming a class are used (no guessing); the
        budget, consecutive failures (with growing backoff) and cancellation
        stop it. Returns (picked indices, labels, per-frame log, report)."""
        from .gateway import BudgetExceeded, GatewayError, extract_json

        n = len(frames)
        order = np.random.default_rng(plan.seed).permutation(n)[: max(0, budget)]
        context = SCENE_TEACHER_CONTEXT if sim else "A video game screenshot."
        helps = SCENE_TEACHER_HELP if sim else {}
        options = "; ".join(
            f"{c}: {helps.get(c, c.replace('_', ' '))}" for c in classes
        )
        prompt = (
            f"{context} Choose the ONE label that fits this image. Labels: {options}. "
            'Reply ONLY with JSON {"label": "<one of the labels>"}.'
        )
        picked, labels, log = [], [], []
        failures = consecutive = 0
        for k, idx in enumerate(order):
            ctx.check()
            frame = frames[idx]
            scale = max(1, 128 // max(1, min(frame.shape[:2])))
            img = (
                np.kron(frame, np.ones((scale, scale, 1), np.uint8))
                if scale > 1
                else frame
            )
            try:
                reply = client.chat(client.image_message(prompt, img), max_tokens=40)
            except BudgetExceeded:
                break
            except GatewayError as e:
                failures += 1
                consecutive += 1
                log.append({"frame": int(idx), "error": e.code})
                if consecutive >= TEACHER_MAX_CONSECUTIVE_FAILURES:
                    break
                pause_until = time.monotonic() + TEACHER_BACKOFF_S * consecutive
                while time.monotonic() < pause_until:
                    ctx.check()  # cancellation still stops it at once
                    time.sleep(0.1)
                continue
            consecutive = 0
            # A route alias may switch upstream models between requests; record
            # which model labeled each frame (some upstreams cannot see images).
            last = (getattr(client, "audit", None) or [{}])[-1]
            served_by = last.get("served_model") or plan.teacher_model
            name = str((extract_json(reply) or {}).get("label", "")).strip()
            if name not in classes:
                log.append(
                    {"frame": int(idx), "unusable": True, "served_by": served_by}
                )
                continue
            picked.append(int(idx))
            labels.append(classes.index(name))
            log.append({"frame": int(idx), "label": name, "served_by": served_by})
            if k % 5 == 0:
                self._progress(rec, teacher_labeled=len(picked), teacher_asked=k + 1)
        audit = getattr(client, "audit", []) or []
        report = {
            "label_source": "teacher",
            "teacher_model": plan.teacher_model,
            "served_models": sorted(
                {a.get("served_model") for a in audit if a.get("served_model")}
            ),
            "frames_available": int(n),
            "asked": len(log),
            "labeled": len(picked),
            "unusable_answers": sum(1 for x in log if x.get("unusable")),
            "failed_requests": failures,
            "requests_used": int(getattr(client, "requests_used", 0)),
            "provenance": "teacher_inferred",
        }
        by_model: dict = {}
        for entry in (x for x in log if "label" in x):
            by_model.setdefault(entry["served_by"], {"labeled": 0})["labeled"] += 1
        if genuine is not None and picked:
            g = np.asarray(genuine)[picked]
            report["agreement_with_genuine"] = round(
                float(np.mean(g == np.asarray(labels))), 4
            )
            pos = 0
            agree: dict = {}
            for entry in log:
                if "label" in entry:
                    agree[entry["served_by"]] = agree.get(entry["served_by"], 0) + int(
                        g[pos] == labels[pos]
                    )
                    pos += 1
            for name_, m in by_model.items():
                m["agreement_with_genuine"] = round(
                    agree.get(name_, 0) / m["labeled"], 4
                )
        elif genuine is not None:
            report["agreement_with_genuine"] = None
        report["by_served_model"] = by_model
        return picked, labels, log, report

    def _teacher_label(self, rec, plan, ctx, client, dataset_id, classes, run_dir):
        """Simulator: the teacher labels a sample of the training split; the
        simulator's genuine labels are compared for information only."""
        # Still in "collecting": labeling is part of preparing the training data.
        self._progress(rec, phase="teacher labeling training frames")
        split = self._split(plan, dataset_id)
        tr = ds.collect_split(self._droot(dataset_id), dataset_id, split["train"])
        budget = max(0, plan.max_teacher_requests - getattr(client, "requests_used", 0))
        picked, labels, log, report = self._ai_label(
            rec,
            plan,
            ctx,
            client,
            tr.frames,
            classes,
            budget,
            genuine=tr.labels,
            sim=plan.platform_id == "research_sim",
        )
        report["train_frames_available"] = report.pop("frames_available")
        rec.metrics["teacher_labels"] = report
        (Path(run_dir) / "teacher_labels.json").write_text(
            json.dumps({"report": report, "labels": log}, indent=1), encoding="utf-8"
        )
        minimum = max(8, 2 * len(classes))
        if len(picked) < minimum:
            raise Blocked(
                f"the teacher labeled only {len(picked)} frames (need {minimum}); "
                "raise the request budget or check the teacher"
            )
        return ds.ArraysForSplit(
            tr.frames[picked],
            np.asarray(labels, dtype=tr.labels.dtype),
            list(tr.episodes),
        )

    # ---- real recordings: AI-labeled training, person-labeled test ---------
    def _raw_frames(self, dataset_id, entries):
        droot = self._droot(dataset_id)
        frames = [ds.load_episode(droot, dataset_id, e)[0] for e in entries]
        return np.concatenate(frames) if frames else np.zeros((0, 1, 1, 3), np.uint8)

    def _run_visual_real(
        self, rec, plan, ctx, run_dir, dataset_id, classes, client
    ) -> None:
        """A dataset collected for labeling: the vision teacher labels frames from
        the training segments (a few whole segments are AI-labeled for
        validation), and the student is scored only on the player's labels from
        the reserved test segments."""
        from . import labeling

        prog = labeling.progress(self._droot(dataset_id), dataset_id)
        if not prog["ready_for_training"]:
            raise Blocked(
                f"label at least {prog['min_needed']} test frames (2+ labels used) first; "
                f"{prog['human_labeled']} labeled"
            )
        m = ds.load_manifest(self._droot(dataset_id), dataset_id)
        tests = [
            e for e in m["episodes"] if (e.get("meta") or {}).get("role") == "test"
        ]
        trains = [
            e for e in m["episodes"] if (e.get("meta") or {}).get("role") == "train"
        ]
        if len(trains) < 2:
            raise Blocked(
                "collect more frames: at least two training segments are needed"
            )
        val_eps = trains[3::4] or trains[-1:]
        fit_eps = [e for e in trains if e not in val_eps]
        fit_frames = self._raw_frames(dataset_id, fit_eps)
        val_frames = self._raw_frames(dataset_id, val_eps)
        budget = max(0, plan.max_teacher_requests - getattr(client, "requests_used", 0))
        val_budget = max(len(classes) * 2, budget // 5)
        self._progress(rec, phase="teacher labeling training frames")
        tp, tl, tlog, trep = self._ai_label(
            rec, plan, ctx, client, fit_frames, classes, budget - val_budget
        )
        self._progress(rec, phase="teacher labeling validation frames")
        vp, vl, vlog, vrep = self._ai_label(
            rec, plan, ctx, client, val_frames, classes, val_budget
        )
        report = dict(trep, validation=vrep, human_test_labels=prog["human_labeled"])
        rec.metrics["teacher_labels"] = report
        (Path(run_dir) / "teacher_labels.json").write_text(
            json.dumps({"report": report, "train": tlog, "validation": vlog}, indent=1),
            encoding="utf-8",
        )
        minimum = max(8, 2 * len(classes))
        if len(tp) < minimum or len(vp) < 2:
            raise Blocked(
                f"the teacher labeled only {len(tp)} training and {len(vp)} validation frames; "
                "raise the request budget or check the teacher"
            )
        train = ds.ArraysForSplit(
            fit_frames[tp], np.asarray(tl, np.int64), [e["episode_id"] for e in fit_eps]
        )
        val = ds.ArraysForSplit(
            val_frames[vp], np.asarray(vl, np.int64), [e["episode_id"] for e in val_eps]
        )
        test = ds.collect_split(
            self._droot(dataset_id), dataset_id, [e["episode_id"] for e in tests]
        )
        rec.artifacts["split_id"] = "labeling:" + ds.split_id(
            {"train": train.episodes, "val": val.episodes, "test": test.episodes}
        )
        self._set(rec, "training", "student learns from the teacher's labels")
        model, info = self._train(
            rec,
            plan,
            ctx,
            self._droot(dataset_id),
            dataset_id,
            len(classes),
            None,
            train_arrays=train,
            val_arrays=val,
        )
        self._set(rec, "evaluating", "scored on your labels (held-out test segments)")
        n_cls = len(classes)
        cand = ev.macro_f1(test.labels, ev.predict_classes(model, test.frames), n_cls)
        cand["episodes"] = len(test.episodes)
        majority = int(np.bincount(test.labels, minlength=n_cls).argmax())
        base = ev.macro_f1(test.labels, np.full_like(test.labels, majority), n_cls)
        pmodel = self._previous_model(plan)
        prev = None
        if pmodel is not None:
            prev = ev.macro_f1(
                test.labels, ev.predict_classes(pmodel, test.frames), n_cls
            )
        rec.metrics["trials"] = [
            dict(trial=1, learning_rate=plan.learning_rate, **info)
        ]
        rec.metrics["test"] = {
            "metric": "macro_f1 on your labels (held-out test segments)",
            "candidate": cand,
            "baseline_majority": base,
            "previous_accepted": prev,
        }
        g = ev.gate(
            cand["macro_f1"],
            base["macro_f1"],
            plan.min_improvement,
            prev["macro_f1"] if prev else None,
        )
        rec.metrics["gate"] = g
        self._finish(
            rec, plan, model, g, dataset_id, run_dir, parity_sample=test.frames
        )

    def _droot(self, dataset_id: str) -> Path:
        """The recordings folder holding ``dataset_id``: the normal one or the chosen Recordings drive."""
        from . import storage

        return storage.root_of(self.data_root, dataset_id)

    def _split(self, plan, dataset_id) -> dict[str, builtins.list[str]]:
        m = ds.load_manifest(self._droot(dataset_id), dataset_id)
        return ds.split_episodes(
            [e["episode_id"] for e in m["episodes"]], plan.split, plan.seed
        )

    def _previous_model(self, plan):
        entry = self.lineage(plan.game_id, plan.task_id).current()
        if entry is None:
            return None
        try:
            return ex.load_bundle(Path(entry["bundle_dir"]))[0]
        except Exception as exc:
            # An unreadable incumbent must never turn a comparison into a first run.
            raise Blocked(f"cannot verify previous accepted model: {exc}") from exc

    def _score_split(
        self, plan, dataset_id, model, n_cls, part, ctx, previous=None
    ) -> SplitScores:
        """One verified read for both models, majority labels and export samples."""
        root = self._droot(dataset_id)
        ids = self._split(plan, dataset_id)[part]
        if self.compact_batches:
            batches = ds.iter_split_batches(
                root, dataset_id, ids, ev.PREDICT_BATCH_SIZE
            )
        else:
            arrays = ds.collect_split(root, dataset_id, ids)
            batches = [(arrays.frames, arrays.labels)]
        labels, candidate, incumbent = [], [], []
        sample = None
        for frames, targets in batches:
            ctx.check()
            if sample is None:
                # Detach the small parity fixture from the larger frame storage.
                sample = frames[:16].copy()
            labels.append(targets)
            candidate.append(ev.predict_classes(model, frames))
            if previous is not None:
                incumbent.append(ev.predict_classes(previous, frames))
        ctx.check()
        if sample is None or not len(sample):
            raise ds.DatasetError(f"no labeled frames in {part} split")
        truth = np.concatenate(labels)

        def score(predictions):
            result = ev.macro_f1(truth, np.concatenate(predictions), n_cls)
            result["episodes"] = len(ids)
            return result

        return SplitScores(
            score(candidate), score(incumbent) if incumbent else None, truth, sample
        )

    def _train(
        self,
        rec,
        plan,
        ctx,
        droot,
        dataset_id,
        n_cls,
        model=None,
        train_arrays=None,
        val_arrays=None,
    ):
        import torch
        from torch.utils.data import DataLoader

        from bot_mmorpg.scripts.models_pytorch import get_model
        from bot_mmorpg.scripts.train_model import train_epoch, validate

        split = self._split(plan, dataset_id)
        if val_arrays is None:  # a labeling dataset records its own split
            rec.artifacts["split_id"] = ds.split_id(split)
            rec.artifacts["split_episode_counts"] = {
                k: len(v) for k, v in split.items()
            }
        # Teacher-labeled training frames replace the train split's labels;
        # validation (and the test, elsewhere) keep genuine labels.
        tr = (
            train_arrays
            if train_arrays is not None
            else ds.collect_split(droot, dataset_id, split["train"])
        )
        va = (
            val_arrays
            if val_arrays is not None
            else ds.collect_split(droot, dataset_id, split["val"])
        )
        torch.manual_seed(plan.seed)
        g = torch.Generator().manual_seed(plan.seed)
        dataset = ds.compact_dataset if self.compact_batches else ds.make_torch_dataset
        collate = ds.normalized_batch if self.compact_batches else None
        if self.compact_batches:
            rec.artifacts["compact_batches"] = True
        train_ds = dataset(tr, n_cls)
        train_dl = DataLoader(
            train_ds,
            batch_size=plan.batch_size,
            shuffle=True,
            generator=g,
            collate_fn=collate,
            num_workers=0,
        )
        calib_dl = DataLoader(
            train_ds,
            batch_size=plan.batch_size,
            shuffle=False,
            num_workers=0,
            collate_fn=collate,
        )
        val_dl = DataLoader(
            dataset(va, n_cls),
            batch_size=plan.batch_size,
            shuffle=False,
            collate_fn=collate,
        )
        device = torch.device("cpu")
        if model is None:
            model = get_model(plan.architecture, num_actions=n_cls, pretrained=False)
            if plan.base_model:  # optional Smart Base; absent = exactly as before
                from .smartbase.loader import load_verified_backbone

                rec.artifacts["base_model"] = load_verified_backbone(
                    model, plan.base_model, self.root, plan.architecture
                )
        opt = torch.optim.AdamW(
            model.parameters(), lr=plan.learning_rate, weight_decay=0.01
        )
        crit = torch.nn.BCEWithLogitsLoss()  # same loss as the legacy trainer
        best_loss, best_state, history = float("inf"), None, []
        t0 = time.monotonic()
        for epoch in range(plan.epochs):
            ctx.check()
            loss = train_epoch(
                model, CancellableLoader(train_dl, ctx), opt, crit, device, epoch
            )
            recalibrate_batchnorm(model, CancellableLoader(calib_dl, ctx))
            vloss, vacc = validate(model, CancellableLoader(val_dl, ctx), crit, device)
            history.append(
                {
                    "epoch": epoch + 1,
                    "train_loss": round(loss, 5),
                    "val_loss": round(vloss, 5),
                    "val_exact_acc": round(vacc, 4),
                }
            )
            self._progress(rec, epoch=epoch + 1, epochs=plan.epochs, last=history[-1])
            if vloss < best_loss:
                best_loss, best_state = vloss, copy.deepcopy(model.state_dict())
        model.load_state_dict(best_state)
        model.eval()
        return model, {
            "train_frames": len(tr.labels),
            "val_frames": len(va.labels),
            "epochs": history,
            "train_seconds": round(time.monotonic() - t0, 2),
        }

    def _finish(
        self, rec, plan, model, gate_result, dataset_id, run_dir, parity_sample
    ) -> None:
        lineage = self.lineage(plan.game_id, plan.task_id)
        if not gate_result["accepted"]:
            lineage.reject(
                {
                    "job_id": rec.job_id,
                    "plan_hash": plan.plan_hash,
                    "metrics": rec.metrics.get("test"),
                }
            )
            self._set(
                rec,
                "rejected",
                "evaluation gate failed: "
                + "; ".join(gate_result["reasons"])
                + "; previous model kept",
            )
            return
        self._set(rec, "exporting")
        model_id = f"autoteach-{plan.game_id}-{rec.job_id[4:]}"
        manifest = ds.load_manifest(self._droot(dataset_id), dataset_id)
        prov: dict[str, int] = {}
        for e in manifest["episodes"]:
            prov[e["provenance"]] = prov.get(e["provenance"], 0) + e["frames"]
        shape = ds.dataset_frames_shape(self._droot(dataset_id), dataset_id)
        prev = lineage.current()
        man = {
            "model_id": model_id,
            "game_id": plan.game_id,
            "platform_id": plan.platform_id,
            "task_id": plan.task_id,
            "mode": plan.mode,
            "teacher_route": plan.teacher_route,
            "architecture": plan.architecture,
            **({"base_model": dict(plan.base_model)} if plan.base_model else {}),
            "plan_hash": plan.plan_hash,
            "dataset_id": dataset_id,
            "split_id": rec.artifacts.get("split_id"),
            "label_schema": manifest["label_schema"],
            "label_provenance": prov,
            "preprocessing": {
                "input_shape": list(shape),
                "color": "RGB",
                "scale": "x/255",
                "layout": "NCHW",
            },
            "metrics": rec.metrics.get("test"),
            "learning_rate": plan.learning_rate,
            "batch_size": plan.batch_size,
            "epochs_total": plan.epochs,
            "parent_model_id": prev["model_id"] if prev else None,
            "intended_use": "your own use on your own PC, at your own responsibility; try it before you rely on it",
        }
        bundle = run_dir / "bundle"
        man = ex.export_bundle(model, bundle, man)
        parity = ex.parity_check(model, bundle, parity_sample[:16])
        offline_check: dict[str, Any] = {"parity": parity}
        if plan.mode == "simulator_teacher":
            with ex.deny_network():
                loaded, _ = ex.load_bundle(bundle)
                offline_check["rollout_network_denied"] = ev.rollout_eval(
                    ev.model_policy(loaded),
                    ev.seeds("test", min(10, plan.eval_episodes)),
                    self.sim_factory,
                )
        rec.metrics["offline_validation"] = offline_check
        if not parity["ok"]:
            raise RuntimeError("exported bundle failed parity check")
        dest = ex.register_candidate(bundle, self.register_root, plan.game_id, model_id)
        rec.artifacts.update(
            {
                "bundle_dir": str(bundle),
                "modelhub_candidate_dir": str(dest),
                "model_id": model_id,
                "weights_sha256": man["weights_sha256"],
                "activated": False,
            }
        )
        lineage.accept(
            {
                "model_id": model_id,
                "job_id": rec.job_id,
                "plan_hash": plan.plan_hash,
                "bundle_dir": str(bundle),
                "modelhub_dir": str(dest),
                "metrics": rec.metrics.get("test"),
                "t": time.time(),
            }
        )
        self._set(
            rec,
            "review_ready",
            "candidate registered in ModelHub for review (not activated)",
        )


def default_manager(data_root: Path) -> AutoTeachManager:
    return AutoTeachManager(data_root)


def cleanup_run(manager: AutoTeachManager, job_id: str) -> None:
    """Delete a finished run's working files (bundle copies in ModelHub stay)."""
    rec = manager.get(job_id)
    if rec is None or rec.state not in TERMINAL_STATES:
        raise ValueError("job is not finished")
    shutil.rmtree(ds.contained(manager.root, "runs", job_id), ignore_errors=True)


__all__ = [
    "ApprovalError",
    "AutoTeachManager",
    "BusyError",
    "JobRecord",
    "Lineage",
    "PlanValidationError",
    "recalibrate_batchnorm",
]
