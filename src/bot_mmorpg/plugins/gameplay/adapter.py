"""Versioned offline gameplay adapter interface, safe control loop and event recorder."""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ADAPTER_VERSION = "gameplay-adapter.v1"

# Free, open-source games run locally through their own API. Adding a game here is a
# reviewed change (licence, offline, no anti-cheat, no online mode).
ALLOWED_OFFLINE_GAMES = frozenset(
    {
        "supertuxkart",
        "flightgear",
        "foobillard",  # private last-ball practice with the offline FooBillard++ engine
        "dust_racing",  # private time trial with the local Dust Racing 2D engine
        "blobby_volley",  # private Blobby Volley 2 matches against a local opponent
        "carracing",
        "lunarlander",
        "crafter",
        "miniworld",
        "minigrid",  # MIT, local DoorKey simulation only
        "luanti-maze",  # the explorer: our own mazes in a new Luanti world on this PC
        "research_sim",
    }
)

SOURCES = ("policy", "hybrid", "teacher", "baseline", "human", "safety")


class AdapterError(RuntimeError):
    pass


@dataclass(frozen=True)
class ActionSpec:
    """One allowed action: continuous within [low, high], or boolean."""

    name: str
    low: float = -1.0
    high: float = 1.0
    boolean: bool = False
    neutral: float = 0.0  # value sent when controls are released


@dataclass
class Observation:
    frame_id: int  # increases with every new picture from the game
    t_monotonic: float
    image: Any = None  # what a vision-only student may see
    info: Dict[str, Any] = field(
        default_factory=dict
    )  # non-secret state the policy may use


class GameAdapter:
    """Base class. Evaluator-only truth goes through :meth:`evaluator_truth` and is never
    part of :class:`Observation`, so it can't reach a vision-only student."""

    game_id = ""

    def __init__(self) -> None:
        if self.game_id not in ALLOWED_OFFLINE_GAMES:
            raise AdapterError(
                f"{self.game_id!r} is not an allowlisted free offline game"
            )

    def reset(self, seed: int, challenge: str) -> Observation:
        raise NotImplementedError

    def observe(self) -> Observation:
        raise NotImplementedError

    def allowed_actions(self) -> List[ActionSpec]:
        raise NotImplementedError

    def step(self, action: Dict[str, float]) -> None:
        raise NotImplementedError

    def status(self) -> Dict[str, Any]:
        """Public episode status: done, outcome, progress (no hidden truth)."""
        raise NotImplementedError

    def evaluator_truth(self) -> Dict[str, Any]:
        return {}

    def request_cancel(self) -> None:
        """Wake a blocking local game, if supported. The loop still owns cleanup."""

    def stop(self) -> None:
        raise NotImplementedError

    # -- helpers ------------------------------------------------------------
    def neutral_action(self) -> Dict[str, float]:
        return {a.name: a.neutral for a in self.allowed_actions()}

    def clamp(self, action: Dict[str, Any]) -> Dict[str, float]:
        """Bound an action to the allowed set; unknown keys are an error, not ignored."""
        specs = {a.name: a for a in self.allowed_actions()}
        unknown = sorted(set(action) - set(specs))
        if unknown:
            raise AdapterError(f"actions not allowed for {self.game_id}: {unknown}")
        out = self.neutral_action()
        for k, v in action.items():
            s = specs[k]
            if s.boolean:
                out[k] = 1.0 if bool(v) else 0.0
            else:
                v = float(v)
                if not math.isfinite(v):
                    raise AdapterError(f"action {k} is not a finite number")
                out[k] = min(s.high, max(s.low, v))
        return out


class EventRecorder:
    """Monotonic, numbered JSONL events: seq, t_mono, frame, source, kind, data."""

    def __init__(self, path: Optional[Path] = None, max_events: int = 1_000_000):
        self.path, self.max_events, self.seq = path, max_events, 0
        self.events: List[Dict[str, Any]] = []
        self._fh = open(path, "w", encoding="utf-8") if path else None
        self._t0 = time.monotonic()

    def emit(self, kind: str, source: str, frame: Optional[int], **data: Any) -> None:
        if source not in SOURCES:
            raise AdapterError(f"unknown action source {source!r}")
        if self.seq >= self.max_events:
            return  # bounded: never grows without limit
        ev = {
            "seq": self.seq,
            "t_mono": round(time.monotonic() - self._t0, 4),
            "frame": frame,
            "source": source,
            "kind": kind,
            "data": data,
        }
        self.seq += 1
        self.events.append(ev) if self._fh is None else self._fh.write(
            json.dumps(ev) + "\n"
        )

    def close(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None


Policy = Callable[[Observation], Dict[str, float]]


class ControlLoop:
    """Runs a policy against an adapter with safety rails.

    - actions are clamped to the adapter's allowed set (unknown ones stop the run);
    - a decision slower than ``max_decision_s`` or a picture that stops changing for
      ``max_stale`` steps stops the run;
    - controls are released (neutral action) and ``stop()`` is called on every exit;
    - every step is recorded with its action source.
    """

    def __init__(self, adapter: GameAdapter, policy: Policy, source: str, recorder: EventRecorder,
                 max_steps: int = 3000, max_decision_s: float = 0.5, max_stale: int = 30):  # fmt: skip
        if source not in SOURCES:
            raise AdapterError(f"unknown action source {source!r}")
        self.adapter, self.policy, self.source, self.rec = (
            adapter,
            policy,
            source,
            recorder,
        )
        self.max_steps, self.max_decision_s, self.max_stale = (
            max_steps,
            max_decision_s,
            max_stale,
        )
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True
        self.adapter.request_cancel()

    def run(self, seed: int, challenge: str) -> Dict[str, Any]:
        ad, rec = self.adapter, self.rec
        reason, steps, stale, last_frame = "max_steps", 0, 0, None
        try:
            obs = ad.reset(seed, challenge)
            rec.emit(
                "reset",
                "safety",
                obs.frame_id,
                seed=seed,
                challenge=challenge,
                adapter=ADAPTER_VERSION,
            )
            for steps in range(1, self.max_steps + 1):
                if self._cancel:
                    reason = "cancelled"
                    break
                obs = ad.observe()
                stale = stale + 1 if obs.frame_id == last_frame else 0
                last_frame = obs.frame_id
                if stale >= self.max_stale:
                    reason = "stale_observation"
                    break
                t0 = time.monotonic()
                raw = self.policy(obs)
                took = time.monotonic() - t0
                if took > self.max_decision_s:
                    reason = "decision_too_slow"
                    rec.emit("watchdog", "safety", obs.frame_id, seconds=round(took, 3))
                    break
                act = ad.clamp(raw)
                ad.step(act)
                rec.emit(
                    "action",
                    self.source,
                    obs.frame_id,
                    action=act,
                    ms=round(took * 1000, 2),
                )
                st = ad.status()
                if st.get("done"):
                    reason = "done"
                    break
        except AdapterError as e:
            reason = "cancelled" if self._cancel else f"refused: {e}"
        finally:
            try:
                ad.step(ad.neutral_action())  # release the controls
                rec.emit("release", "safety", last_frame)
            except Exception:  # noqa: BLE001 -- the game may already be gone
                pass
            ad.stop()
            rec.emit("stop", "safety", last_frame, reason=reason)
        st = ad.status()
        return {
            "reason": reason,
            "steps": steps,
            "status": st,
            "truth": ad.evaluator_truth(),
        }
