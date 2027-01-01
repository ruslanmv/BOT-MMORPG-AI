"""Play mode (G07), backend: let a verified AI play a FREE, OFFLINE game, with Stop always working.

A run starts only from a **registered** play policy: a game on
:data:`~.adapter.ALLOWED_OFFLINE_GAMES`, an adapter that starts the game locally, a policy, and the
evidence that it passed its pre-declared closed-loop test (e.g. G05 CarRacing). Online play is
refused. The run goes through the G04 :class:`~.adapter.ControlLoop` (clamped actions, watchdog,
frozen-picture stop, controls released on every exit) in a background thread; Stop cancels it and,
if the loop does not end in time, releases the controls itself. One run at a time.

Nothing here reads another process's memory, sends input to commercial games or touches
consoles; those stay observation-only.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .adapter import (
    ALLOWED_OFFLINE_GAMES,
    AdapterError,
    ControlLoop,
    EventRecorder,
    GameAdapter,
)

PLAY_SOURCES = ("policy", "hybrid")  # baselines and teachers never run in Play mode


class PlayError(RuntimeError):
    """A Play request that is refused (not an internal failure)."""


@dataclass
class PlayPolicy:
    policy_id: str
    game_id: str
    title: str
    source: (
        str  # "policy" (learned end to end) or "hybrid" (learned part + simple rule)
    )
    evidence: str  # where the passed closed-loop test is written down
    adapter_factory: Callable[[], GameAdapter]
    policy_factory: Callable[[GameAdapter], Callable]
    max_steps: int = 3000
    max_decision_s: float = 0.5
    notes: str = ""


@dataclass
class _Run:
    policy_id: str
    seed: int
    state: str = "starting"  # starting, running, stopping, finished, stopped, error
    started: float = field(default_factory=time.monotonic)
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    loop: Optional[ControlLoop] = None
    adapter: Optional[GameAdapter] = None
    thread: Optional[threading.Thread] = None


class PlayManager:
    def __init__(self, data_root: Path, stop_timeout_s: float = 10.0) -> None:
        self.root = Path(data_root)
        self.stop_timeout_s = stop_timeout_s
        self._policies: Dict[str, PlayPolicy] = {}
        self.store_versions: set = (
            set()
        )  # (policy_id, revision) registered from the store
        self._run: Optional[_Run] = None
        self._lock = threading.Lock()

    # -- registry ------------------------------------------------------------------
    def register(self, p: PlayPolicy) -> None:
        if p.game_id not in ALLOWED_OFFLINE_GAMES:
            raise PlayError(f"{p.game_id!r} is not an allowlisted free offline game")
        if p.source not in PLAY_SOURCES:
            raise PlayError(f"source {p.source!r} cannot run in Play mode")
        if not p.evidence:
            raise PlayError(
                "a play policy needs the evidence of its passed closed-loop test"
            )
        self._policies[p.policy_id] = p

    def unregister(self, policy_id: str) -> None:
        self._policies.pop(policy_id, None)

    def policies(self) -> List[Dict[str, Any]]:
        return [
            {"policy_id": p.policy_id, "game_id": p.game_id, "title": p.title,
             "source": p.source, "evidence": p.evidence, "notes": p.notes}
            for p in self._policies.values()
        ]  # fmt: skip

    # -- run control -------------------------------------------------------------
    def start(
        self, policy_id: str, seed: int = 0, online: bool = False
    ) -> Dict[str, Any]:
        if online:
            raise PlayError("online play is never automated")
        p = self._policies.get(policy_id)
        if p is None:
            raise PlayError(f"unknown play policy {policy_id!r}")
        with self._lock:
            if self._run and self._run.state in ("starting", "running", "stopping"):
                raise PlayError("a game is already being played; stop it first")
            run = _Run(policy_id=policy_id, seed=int(seed))
            self._run = run
        log_dir = self.root / "play"
        log_dir.mkdir(parents=True, exist_ok=True)
        # Store policy IDs contain a colon, which Windows forbids in filenames.
        log_name = re.sub(r"[^a-zA-Z0-9._-]", "_", policy_id)
        rec = EventRecorder(log_dir / f"{log_name}-{time.time_ns()}.jsonl")

        def work() -> None:
            try:
                run.adapter = p.adapter_factory()
                run.loop = ControlLoop(run.adapter, p.policy_factory(run.adapter), p.source, rec,
                                       max_steps=p.max_steps, max_decision_s=p.max_decision_s)  # fmt: skip
                # Stop may arrive before the adapter is ready.
                if run.state == "stopping":
                    run.loop.cancel()
                    _cancel_startup(run.adapter)
                run.state = "running" if run.state == "starting" else run.state
                run.result = run.loop.run(run.seed, "play")
                run.state = (
                    "stopped" if run.result.get("reason") == "cancelled" else "finished"
                )
            except Exception as e:  # noqa: BLE001 -- reported, never raised into the sidecar
                run.error, run.state = f"{type(e).__name__}: {e}"[:300], "error"
                _release(run.adapter)
            finally:
                rec.close()

        run.thread = threading.Thread(
            target=work, name=f"play-{policy_id}", daemon=True
        )
        run.thread.start()
        return self.status()

    def stop(self) -> Dict[str, Any]:
        run = self._run
        if run is None or run.state not in ("starting", "running", "stopping"):
            return self.status()
        run.state = "stopping"
        if run.loop is not None:
            run.loop.cancel()
            _cancel_startup(run.adapter)
        if run.thread is not None:
            run.thread.join(self.stop_timeout_s)
        if run.thread is not None and run.thread.is_alive():
            # the game did not answer in time: release the controls ourselves
            _release(run.adapter)
            run.state, run.error = "stopped", "stop timed out; controls released"
        return self.status()

    def status(self) -> Dict[str, Any]:
        run = self._run
        if run is None:
            return {"state": "idle"}
        out: Dict[str, Any] = {"state": run.state, "policy_id": run.policy_id, "seed": run.seed,
                               "seconds": round(time.monotonic() - run.started, 1)}  # fmt: skip
        if run.result:
            out["reason"] = run.result.get("reason")
            out["steps"] = run.result.get("steps")
            out["game"] = run.result.get("status")
        elif run.state in ("starting", "running") and hasattr(run.adapter, "live"):
            try:
                out["live"] = (
                    run.adapter.live()
                )  # e.g. the map the explorer draws; only for the screen
            except Exception:  # noqa: BLE001 -- never let the picture on the screen disturb the game
                pass
        if run.error:
            out["error"] = run.error
        return out


def _cancel_startup(adapter: Optional[GameAdapter]) -> None:
    # Only opt-in adapters. Preserve the timeout and neutral release for all games.
    cancel = getattr(adapter, "cancel_startup", None)
    if callable(cancel):
        try:
            cancel()
        except Exception:  # noqa: BLE001 -- still enforce the timeout and neutral release
            pass


def _release(adapter: Optional[GameAdapter]) -> None:
    if adapter is None:
        return
    try:
        adapter.step(adapter.neutral_action())
    except (AdapterError, Exception):  # noqa: BLE001 -- the game may already be gone
        pass
    try:
        adapter.stop()
    except Exception:  # noqa: BLE001
        pass
