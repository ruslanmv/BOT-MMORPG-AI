"""Teach it to play, "all my keys + mouse": train the player's own recordings with ``ai_training/mmorpg_trainer.py``.

docs/teach-to-play.md, docs/mmorpg-production-review.md. Rules every training here follows:

* it starts only from the exact plan the player approved: the plan names the recordings (with a fingerprint of each),
  the rounds and the check, and its sha256 must match the approved one;
* it runs in its **own process** at low priority: the app stays quick, ■ Cancel really stops it, a crash in the
  training never takes the app down, and only that process is cut off from the network;
* the check is honest (parts of the play the AI never saw, against the best player who doesn't look at the picture);
  only an AI that passes is saved, and registered in ModelHub as ``testing``, never activated.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

PLAN_KIND = "mmorpg_imitation.v2"
# learning steps to aim for, fewest and most rounds: a short recording needs more rounds, a long one fewer
EFFORT = {"quick": (400, 4, 12), "balanced": (1200, 8, 30), "thorough": (2500, 12, 50)}
BATCH = 32
MARK = "@@ "  # our lines on the training process's output


class PlanError(ValueError):
    pass


def plan_hash(plan: Dict[str, Any]) -> str:
    # The plan goes to the screen and comes back with the approval. JavaScript has one kind of number: 1.0 returns as 1.
    # Both must give the same hash, or no player could ever start a training.
    body = {
        k: int(v) if isinstance(v, float) and v.is_integer() else v
        for k, v in plan.items()
        if k != "plan_hash"
    }
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def fingerprint(root: Path, dataset_id: str) -> str:
    """sha256 of the recording's list of parts (which names the sha256 of each part)."""
    from ..ai_training import dataset as ds

    d = ds.contained(root, ds.safe_id(dataset_id, "dataset_id"))
    return hashlib.sha256((d / "manifest.json").read_bytes()).hexdigest()


def make_plan(
    data_root: Path,
    dataset_id: str,
    game: str,
    effort: str = "balanced",
    more: Sequence[str] = (),
) -> Dict[str, Any]:
    from ..ai_training import dataset as ds
    from ..ai_training import mmorpg_trainer as mt
    from ..ai_training import storage
    from ..ai_training.aim_net import ARCHITECTURE as WITH_AIM

    # the normal folder or the Recordings drive
    root = storage.root_of(Path(data_root), ds.safe_id(dataset_id))
    ids = list(dict.fromkeys([ds.safe_id(dataset_id), *(ds.safe_id(m) for m in more)]))
    # one training reads one folder: recordings kept on the other drive are left out (a missing one still fails)
    ids = [ids[0], *(d for d in ids[1:] if (root / d).is_dir() or not storage.find(Path(data_root), d).is_dir())]  # fmt: skip
    schema = mt.mmorpg_schema(root, ids[0])  # TrainerError if not such a recording
    pictures = 0
    for did in ids:
        if list(mt.mmorpg_schema(root, did)["actions"]) != list(schema["actions"]):
            raise mt.TrainerError(
                f"{did} was recorded in another way: train it on its own"
            )
        pictures += sum(int(e["frames"]) for e in ds.load_manifest(root, did)["episodes"])  # fmt: skip
    effort = effort if effort in EFFORT else "balanced"
    steps, fewest, most = EFFORT[effort]
    per_round = max(1, min(int(0.7 * pictures), mt.MAX_PICTURES) // BATCH)
    plan = {
        "kind": PLAN_KIND,
        "dataset_id": ids[0],
        "datasets": ids,
        "fingerprints": {d: fingerprint(root, d) for d in ids},
        "pictures": pictures,
        "game_id": ds.safe_id(
            game.lower().replace(" ", "_")[:40] or "my_game", "game_id"
        ),
        "architecture": WITH_AIM if schema.get("space") == "keys" else "mobilenet_v3",
        "epochs": max(fewest, min(most, math.ceil(steps / per_round))),
        "effort": effort,
        "batch_size": BATCH,
        "learning_rate": 1e-3,
        "seed": 0,
        "mouse_weight": 1.0,
        "actions": len(schema["actions"]),
        "gate": "on parts of the play it never saw, better than any fixed set of keys (micro-F1 and macro-F1)",
    }
    plan["plan_hash"] = plan_hash(plan)
    return plan


def train_plan(
    data_root: Path,
    plan: Dict[str, Any],
    on_progress: Callable[[Dict[str, Any]], None] = lambda info: None,
    train: Optional[Callable[..., Dict[str, Any]]] = None,
    export: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Train, check and (when it passes) save one approved plan. Returns what the screen shows."""
    from ..ai_training import export as ex
    from ..ai_training import mmorpg_trainer as mt
    from ..ai_training import storage

    data_root = Path(data_root)
    root = storage.root_of(data_root, plan["dataset_id"])
    extra: Dict[str, Any] = {}
    if train is None:
        extra = {"more_datasets": plan.get("datasets", [])[1:], "on_progress": on_progress}  # fmt: skip
    with ex.deny_network():  # training and the check are fully offline
        res = (train or mt.train)(root, plan["dataset_id"], architecture=plan["architecture"], epochs=plan["epochs"],
                                  batch_size=plan["batch_size"], learning_rate=plan["learning_rate"],
                                  seed=plan["seed"], mouse_weight=plan["mouse_weight"], **extra)  # fmt: skip
    scores = ("micro_f1", "macro_f1", "exact_match")
    out = {
        "phase": "trained", "accepted": bool(res["gate"]["accepted"]), "reasons": res["gate"]["reasons"],
        "test": {k: res["test"]["actions"].get(k) for k in scores},
        "baseline": {k: res["baseline_test"]["actions"].get(k) for k in scores},
        "mouse_mae_xy": (res["test"].get("mouse") or {}).get("mae_xy"),
        "keys": res["test"].get("keys"), "look": res["test"].get("look"), "aim": res["test"].get("aim"), "too_rare": res.get("too_rare"),
        "frames": res.get("frames"), "seconds": res.get("train_seconds"), "device": res.get("device"),
    }  # fmt: skip
    if res["gate"]["accepted"]:
        on_progress({"stage": "saving"})
        bundle = (
            data_root
            / "premium"
            / "mmorpg_runs"
            / f"{plan['dataset_id']}-{time.strftime('%Y%m%d-%H%M%S')}"
        )
        man = (export or mt.export_candidate)(
            res, root, plan["dataset_id"], plan["game_id"], bundle, data_root
        )
        out.update(model_id=man.get("model_id"), bundle=str(bundle))
    return out


# --------------------------------------------------------------------------- the training process

_START = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from bot_mmorpg.plugins.gameplay.teach_mmo import worker; raise SystemExit(worker())"
)


def wait_until_the_app_closes(every: float = 1.0) -> None:
    """Returns once the other end of our stdin pipe is gone: the app was closed, or it crashed.

    Windows: never *wait* in a read here. While a thread sits in a blocking read on stdin, loading a native
    library (numpy, torch) in another thread can wait for that same handle, and the training froze for ever
    (CI on Windows, 2026-12-25). Looking into the pipe (PeekNamedPipe) returns at once.
    """
    if os.name != "nt":
        while os.read(0, 4096):  # returns nothing once the app is gone
            pass
        return
    import ctypes
    import msvcrt
    from ctypes import wintypes

    peek = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
    peek.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID]  # fmt: skip
    peek.restype = wintypes.BOOL
    pipe = msvcrt.get_osfhandle(0)
    while peek(pipe, None, 0, None, None, None):
        time.sleep(every)


def worker() -> int:
    """The training process: one job as JSON on stdin, progress and the result as JSON lines on stdout."""
    job = json.loads(sys.stdin.readline())

    def leave_with_the_app() -> None:
        wait_until_the_app_closes()
        os._exit(3)

    threading.Thread(target=leave_with_the_app, daemon=True).start()
    if hasattr(os, "nice"):
        os.nice(5)  # Windows: the priority is set when the process is created

    def say(**line: Any) -> None:
        sys.stdout.write(MARK + json.dumps(line) + "\n")
        sys.stdout.flush()

    try:
        say(result=train_plan(Path(job["data_root"]), job["plan"], lambda info: say(progress=info)))  # fmt: skip
        return 0
    except Exception as err:  # noqa: BLE001 - goes to the screen; the details to the log
        import traceback

        traceback.print_exc()
        say(error=plain(err))
        return 1


def plain(err: BaseException) -> str:
    """An error in words a player understands; unknown ones with their name, for a bug report."""
    from ..ai_training.mmorpg_trainer import TrainerError

    if isinstance(err, MemoryError):
        return "Your PC ran out of memory. Close other programs (your game too) and train again."
    if type(err) in (TrainerError, PlanError):
        return str(err)
    return f"{type(err).__name__}: {err}"


class MmoTrainer:
    """One training at a time; ``status()`` is polled by the screen. ``train_fn``/``export_fn``: tests, in this process."""

    def __init__(self, data_root: Path, train_fn: Optional[Callable[..., Dict[str, Any]]] = None,
                 export_fn: Optional[Callable[..., Dict[str, Any]]] = None) -> None:  # fmt: skip
        self.data_root = Path(data_root)
        self._train, self._export = train_fn, export_fn
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._proc: Optional[subprocess.Popen] = None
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
        from ..ai_training import storage

        root = storage.root_of(self.data_root, str(plan.get("dataset_id", "")))
        for did, sha in (plan.get("fingerprints") or {}).items():
            try:
                same = fingerprint(root, did) == sha
            except OSError:
                same = False
            if not same:
                raise PlanError(
                    "a recording changed after you approved the plan: show the plan again and approve it"
                )
        self._cancel.clear()
        self.state = {
            "phase": "training",
            "plan_hash": approved_hash,
            "dataset_id": plan["dataset_id"],
            "game_id": plan["game_id"],
            "progress": {"stage": "loading"},
        }
        self._thread = threading.Thread(
            target=self._run, args=(dict(plan),), daemon=True
        )
        self._thread.start()
        return self.status()

    def cancel(self) -> Dict[str, Any]:
        """Stop the training that is running now. Nothing of it is kept."""
        self._cancel.set()
        proc = self._proc
        saving = (self.status().get("progress") or {}).get("stage") == "saving"
        if (
            proc is not None and proc.poll() is None and not saving
        ):  # a few seconds of saving are let finish
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=15)
        if self._thread is not None:
            self._thread.join(timeout=10)
            if (
                self._thread.is_alive()
                and proc is not None
                and proc.poll() is not None
                and not saving
            ):
                # Windows: a helper of the training can keep its output pipe open for a moment after it was stopped,
                # so the reading thread may still wait; the training itself has ended, so say so now.
                self._set(phase="cancelled", progress={})
        return self.status()

    def _run(self, plan: Dict[str, Any]) -> None:
        try:
            if self._train is not None:
                self._set(**train_plan(self.data_root, plan, train=self._train, export=self._export))  # fmt: skip
            else:
                self._run_process(plan)
        except Exception as err:  # noqa: BLE001 - shown to the user, never hidden
            self._set(phase="error", error=f"{type(err).__name__}: {err}")

    def _run_process(self, plan: Dict[str, Any]) -> None:
        import bot_mmorpg

        source = str(Path(bot_mmorpg.__file__).resolve().parents[1])
        folder = self.data_root / "premium" / "mmorpg_runs"
        folder.mkdir(parents=True, exist_ok=True)
        log = folder / "last-training.log"
        how: Dict[str, Any] = {}
        if os.name == "nt":  # no black window, below normal priority
            how["creationflags"] = 0x08000000 | 0x00004000
        result: Optional[Dict[str, Any]] = None
        error: Optional[str] = None
        with open(log, "wb") as err:
            proc = subprocess.Popen([sys.executable, "-u", "-c", _START, source], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=err, **how)  # fmt: skip
            self._proc = proc
            try:
                job = {"data_root": str(self.data_root), "plan": plan}
                proc.stdin.write((json.dumps(job) + "\n").encode())  # type: ignore[union-attr]
                proc.stdin.flush()  # type: ignore[union-attr]  # stays open: it closes when the app does
                for raw in proc.stdout:  # type: ignore[union-attr]
                    line = raw.decode("utf-8", "replace")
                    if not line.startswith(MARK):
                        continue
                    msg = json.loads(line[len(MARK) :])
                    if "progress" in msg:
                        self._set(progress=msg["progress"])
                    result, error = msg.get("result", result), msg.get("error", error)
                code = proc.wait()
            finally:
                if proc.poll() is None:
                    proc.kill()
                for pipe in (proc.stdin, proc.stdout):
                    try:
                        pipe.close()  # type: ignore[union-attr]
                    except OSError:
                        pass
                self._proc = None
        if result is not None:
            self._set(**result)
        elif self._cancel.is_set():
            self._set(phase="cancelled", progress={})
        else:
            self._set(phase="error", error=error or (
                f"The training stopped by itself (code {code}). Most often the PC ran out of memory: close other "
                "programs (your game too) and train again."), log=_tail(log))  # fmt: skip


def _tail(path: Path, lines: int = 12) -> List[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
    except OSError:
        return []
