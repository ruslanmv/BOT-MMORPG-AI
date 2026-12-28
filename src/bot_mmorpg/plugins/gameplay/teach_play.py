"""Teach it to play (CarRacing): the in-app path Teach -> Train -> Play test -> ▶ Play.

Design: docs/teach-to-play.md. Everything here is additive and offline:

1. **Teach**: the simulator's own track-following teacher drives new tracks in an off-screen CarRacing
   (automatic teaching stays in the simulator); every 2nd frame is saved with the teacher's steering as one
   of 5 classes. Short random pushes off the line (not saved) let the model see recoveries.
2. **Train**: the UI proposes a normal AutoTeach plan for that dataset through the existing ``/premium/plan``
   route and starts it with the user's approved hash through ``/premium/jobs`` (nothing new here: same gate).
3. **Play test**: the trained model drives 5 tracks it never saw, through the same ControlLoop as ▶ Play,
   against driving straight. Pre-declared rule (the G05 rule, docs/g05-carracing-driving.md): track covered
   >= straight + 0.25 and >= 0.40, time on grass <= 0.25. The result is written as ``play_manifest.json``
   (``play-package.v1``, ``origin: "mine"``) next to the model's bundle.
4. **▶ Play**: :func:`.packages.scan` lists the user's own models whose play test passed (see ``scan_mine``).

The game is CarRacing-v3 (Gymnasium, MIT; free and offline). Nothing is uploaded or published.
"""

from __future__ import annotations

import json
import math
import random
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

GAME_ID = "carracing"
CLASSES = ["hard_left", "left", "straight", "right", "hard_right"]
STEER_VALUES = {
    "hard_left": -0.8,
    "left": -0.35,
    "straight": 0.0,
    "right": 0.35,
    "hard_right": 0.8,
}
EFFORT_TRACKS = {"quick": 12, "balanced": 24, "thorough": 40}
EVERY = 2  # save every 2nd frame
BLOCK = 40  # frames per dataset episode (consecutive)
TEST_TRACKS = 5
RULE = {"over_straight": 0.25, "min_progress": 0.40, "max_grass": 0.25}
RULE_TEXT = (
    "track covered >= driving straight + 0.25 and >= 0.40, time on grass <= 0.25, "
    f"on {TEST_TRACKS} tracks it never saw"
)


def steer_bin(s: float) -> str:
    if s <= -0.55:
        return "hard_left"
    if s <= -0.15:
        return "left"
    if s < 0.15:
        return "straight"
    if s < 0.55:
        return "right"
    return "hard_right"


def _nearest(track, x: float, y: float, hint: int) -> int:
    n = len(track)
    best, bi = 1e18, hint
    for k in range(-15, 40):  # the car only moves forward along the track
        i = (hint + k) % n
        d = (track[i][2] - x) ** 2 + (track[i][3] - y) ** 2
        if d < best:
            best, bi = d, i
    return bi


class Teacher:
    """The simulator's track-following driver (it reads the track: privileged, used only to teach)."""

    def __init__(self, rnd: random.Random) -> None:
        self.i, self.rnd = 0, rnd

    def steer(self, u) -> float:
        tr, hull = u.track, u.car.hull
        self.i = _nearest(tr, hull.position[0], hull.position[1], self.i)
        tx, ty = tr[(self.i + 5) % len(tr)][2:4]
        f = hull.GetWorldVector((0, 1))
        dx, dy = tx - hull.position[0], ty - hull.position[1]
        ang = math.atan2(f[0] * dy - f[1] * dx, f[0] * dx + f[1] * dy)
        return max(-1.0, min(1.0, -2.5 * ang + self.rnd.gauss(0, 0.08)))


def selection(dataset_id: str, effort: str = "balanced") -> Dict[str, Any]:
    """The AutoTeach plan selection for a Teach-it-to-play dataset (sent to the existing /premium/plan)."""
    return {
        "game_id": "custom",
        "platform_id": "steam_pc",
        "connector_id": "steam_pc_window",
        "mode": "visual_only",
        "task_id": "scene_recognition",
        "effort": effort if effort in ("quick", "balanced", "thorough") else "balanced",
        "teacher_route": "none",
        "dataset_id": dataset_id,
    }


def verdict(student: Dict[str, float], straight: Dict[str, float]) -> str:
    ok = (
        student["progress"] >= straight["progress"] + RULE["over_straight"]
        and student["progress"] >= RULE["min_progress"]
        and student["grass"] <= RULE["max_grass"]
    )
    return "PASS" if ok else "FAIL"


def play_manifest(job_id: str, results: Dict[str, Any], v: str) -> Dict[str, Any]:
    return {
        "schema": "play-package.v1",
        "kind": "runnable",
        "origin": "mine",  # trained on this PC by its user; never uploaded
        "game_id": GAME_ID,
        "job_id": job_id,
        "controller": {
            "kind": "hybrid",
            "note": "the model steers from the picture; gas and brake follow a shared speed rule",
        },
        "action_space": [{"steer_classes": dict(STEER_VALUES)}],
        "evidence": {
            "metric": "track_covered",
            "verdict": v,
            "pass_rule": RULE_TEXT,
            **results,
        },
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


class TeachPlay:
    """One Teach or Play-test task at a time, in a background thread; ``status()`` is polled by the UI."""

    def __init__(
        self,
        data_root: Path,
        adapter_factory: Optional[Callable[[], Any]] = None,
        steps: Optional[int] = None,
        test_tracks: int = TEST_TRACKS,
        key_check: Optional[Callable[[], List[str]]] = None,
        me_source_factory: Optional[Callable[[], Any]] = None,
        countdown_s: float = 5.0,
        me_clock: Optional[Callable[[], float]] = None,
        me_sleep: Optional[Callable[[float], None]] = None,
        mouse_snapshot: Optional[Callable[[], Any]] = None,
    ) -> None:
        self.data_root = Path(data_root)
        self._key_check = key_check  # "I'm the teacher": the player's own keyboard (tests pass a fake)
        self._me_source = me_source_factory
        self.countdown_s = countdown_s
        self._mouse = (
            mouse_snapshot  # MMORPG layout: the player's own mouse (tests pass a fake)
        )
        self._me_time = {
            k: v for k, v in (("clock", me_clock), ("sleep", me_sleep)) if v
        }  # tests: fake time
        self._factory = adapter_factory
        self._steps = steps
        self.test_tracks = test_tracks
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.state: Dict[str, Any] = {"phase": "idle"}

    # ------------------------------------------------------------ helpers
    def _adapter(self):
        if self._factory:
            return self._factory()
        from .games.carracing import CarRacingAdapter

        return CarRacingAdapter(
            render="rgb_array"
        )  # off-screen: teaching and testing need no window

    def _n_steps(self) -> int:
        from .games import carracing

        return self._steps or carracing.STEPS

    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.state)

    def _set(self, **kw) -> None:
        with self._lock:
            self.state.update(kw)

    def stop(self) -> Dict[str, Any]:
        self._stop.set()
        return self.status()

    def _run(self, target: Callable[[], None]) -> Dict[str, Any]:
        if self.busy():
            raise RuntimeError("busy: wait for the current step to finish")
        self._stop.clear()
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()
        return self.status()

    # ------------------------------------------------------------ 1. Teach
    def start_record(self, effort: str = "balanced") -> Dict[str, Any]:
        tracks = EFFORT_TRACKS.get(effort, EFFORT_TRACKS["balanced"])
        dataset_id = "carracing-play-" + datetime.now(timezone.utc).strftime(
            "%Y%m%d-%H%M%S"
        )
        self.state = {
            "phase": "recording",
            "done": 0,
            "total": tracks,
            "dataset_id": dataset_id,
            "effort": effort,
        }
        return self._run(lambda: self._record(dataset_id, tracks, effort))

    def start_record_me(
        self,
        game: str,
        seconds: float = 120,
        effort: str = "balanced",
        layout: str = "wasd",
    ) -> Dict[str, Any]:
        """ "I'm the teacher": the player plays any PC game; the app records the screen + their W A S D / Space."""
        from . import teach_me as tm

        if self.busy():
            raise RuntimeError("busy: wait for the current step to finish")
        seconds = max(
            30.0, min(float(seconds), tm.MAX_SECONDS)
        )  # >= 3 dataset episodes for train/val/test
        source, source_name = tm.open_source(
            self.data_root, self._me_source
        )  # PermissionError for capture cards
        dataset_id = tm.dataset_id_for(game)
        layout = layout if layout in tm.LAYOUTS else "wasd"
        self.state = {"phase": "countdown", "teacher": "me", "game": game, "dataset_id": dataset_id, "layout": layout,
                      "effort": effort, "seconds": seconds, "done": 0, "total": int(seconds * tm.FPS), "source": source_name}  # fmt: skip
        return self._run(
            lambda: self._record_me(
                tm, source, game, dataset_id, seconds, effort, layout
            )
        )

    def _record_me(
        self, tm, source, game, dataset_id, seconds, effort, layout="wasd"
    ) -> None:
        from ..ai_training import dataset as ds
        from ..ai_training import storage
        from . import inputs

        # the Recordings drive when one is chosen
        root, watcher = storage.write_root(self.data_root), None
        try:
            end = (
                time.monotonic() + self.countdown_s
            )  # time to switch to the game window
            while time.monotonic() < end and not self._stop.is_set():
                time.sleep(0.1)
            opener = getattr(source, "open", None)
            if callable(opener):
                opener()  # capture sources must be opened before reading (FrameSource contract)
            how: Dict[str, Any] = {
                "key_check": self._key_check,
                "mouse_snapshot": self._mouse,
            }
            if self._key_check is None:
                watcher = inputs.InputWatcher().start()  # every key and mouse button of the player  # fmt: skip
                how = {"watcher": watcher, "cursor": inputs.cursor_state}
            self._set(phase="recording")
            tm.beep("start")

            def writer(classes):
                w = ds.DatasetWriter(
                    root,
                    dataset_id,
                    purpose=f"I'm the teacher: {game} (the player's own play)",
                    game_id="custom",
                    platform_id="steam_pc",
                    label_classes=classes,
                    source=f"teach_me: the game window + the player's keys and mouse, {int(seconds)} s",
                )
                w.manifest["game"] = game
                w.manifest["layout"] = layout
                return w

            n, counts = tm.record(
                writer_factory=writer,
                source=source,
                seconds=seconds,
                stop=self._stop.is_set,
                progress=lambda k, c: self._set(done=k, per_class=c),
                layout=layout,
                note=self._set,
                **how,
                **self._me_time,
            )
            tm.beep("end")
            if n < 3 * tm.BLOCK:
                self._drop_dataset(root, dataset_id)
                raise RuntimeError(
                    "too few pictures were recorded; play a bit longer (at least 30 seconds)"
                )
            self._set(
                phase="recorded",
                paused="",
                frames=n,
                per_class=counts,
                selection=selection(dataset_id, effort),
            )
        except Exception as err:  # noqa: BLE001 - shown to the user, never hidden
            text = str(err) if type(err) is RuntimeError else f"{type(err).__name__}: {err}"  # fmt: skip
            self._set(phase="error", error=text)
        finally:
            for closing in (watcher, source):
                stop = getattr(closing, "stop", None) or getattr(closing, "close", None)
                if callable(stop):
                    try:
                        stop()
                    except Exception:  # noqa: BLE001
                        pass

    @staticmethod
    def _drop_dataset(root: Path, dataset_id: str) -> None:
        """Remove the few seconds this recording just wrote."""
        import shutil

        from ..ai_training import dataset as ds

        shutil.rmtree(ds.contained(root, ds.safe_id(dataset_id, "dataset_id")), ignore_errors=True)  # fmt: skip

    def _record(self, dataset_id: str, tracks: int, effort: str) -> None:
        import numpy as np

        from ..ai_training import dataset as ds
        from .games.carracing import speed_rule

        try:
            ad = self._adapter()
            frames: List[Any] = []
            labels: List[int] = []
            base = random.Random(time.time_ns()).randrange(
                10_000, 1_000_000
            )  # new tracks every time
            for k in range(tracks):
                if self._stop.is_set():
                    raise RuntimeError("stopped")
                seed = base + k
                rnd = random.Random(seed * 7 + 1)
                teacher, push = Teacher(rnd), {"left": 0, "s": 0.0}
                ad.reset(seed, "teach")
                ep_f, ep_l = [], []
                for step in range(self._n_steps()):
                    u = ad.env.unwrapped
                    s = teacher.steer(u)
                    obs = ad.observe()
                    act_s = s
                    if (
                        push["left"] <= 0 and rnd.random() < 0.02
                    ):  # a short push off the line
                        push.update(left=rnd.randint(4, 10), s=rnd.choice([-0.8, 0.8]))
                    if push["left"] > 0:
                        push["left"] -= 1
                        act_s = push["s"]  # not saved as an example
                    elif step % EVERY == 0:
                        ep_f.append(
                            np.ascontiguousarray(obs.image[:84, :96], dtype=np.uint8)
                        )
                        ep_l.append(CLASSES.index(steer_bin(s)))
                    ad.step({"steer": act_s, **speed_rule(obs.info["speed"])})
                    if ad.status()["done"]:
                        break
                frames.append(ep_f)
                labels.append(ep_l)
                self._set(done=k + 1)
            ad.stop()
            from ..ai_training import storage

            w = ds.DatasetWriter(
                storage.write_root(self.data_root),
                dataset_id,
                purpose="Teach it to play: CarRacing steering from the picture (the simulator's teacher drives)",
                game_id="custom",
                platform_id="steam_pc",
                label_classes=CLASSES,
                source=f"teach_play CarRacing-v3, {tracks} new tracks, effort {effort}",
            )
            n, e = 0, 0
            for ep_f, ep_l in zip(frames, labels):
                for start in range(0, len(ep_f), BLOCK):
                    f, lab = ep_f[start : start + BLOCK], ep_l[start : start + BLOCK]
                    if len(f) < 4:
                        continue
                    w.add_episode(
                        f"ep-{e:04d}",
                        np.stack(f),
                        np.array(lab, np.int64),
                        provenance="teacher_simulator",
                    )
                    n, e = n + len(f), e + 1
            w.save()
            counts = {
                c: sum(lab.count(i) for lab in labels) for i, c in enumerate(CLASSES)
            }
            self._set(
                phase="recorded",
                frames=n,
                per_class=counts,
                selection=selection(dataset_id, effort),
            )
        except Exception as err:  # noqa: BLE001 - shown to the user, never hidden
            self._set(phase="error", error=f"{type(err).__name__}: {err}")

    # ------------------------------------------------------------ 3. Play test
    def bundle_dir(self, job_id: str) -> Path:
        from ..ai_training.dataset import safe_id

        return self.data_root / "premium" / "runs" / safe_id(job_id) / "bundle"

    def start_test(self, job_id: str) -> Dict[str, Any]:
        b = self.bundle_dir(job_id)
        if not (b / "student_manifest.json").is_file():
            raise FileNotFoundError("no trained model for this job yet")
        self.state = {
            "phase": "testing",
            "done": 0,
            "total": 2 * self.test_tracks,
            "job_id": job_id,
        }
        return self._run(lambda: self._test(job_id, b))

    def _drive(self, ad, policy, seed: int) -> Dict[str, float]:
        from .adapter import ControlLoop, EventRecorder

        rec = EventRecorder(None)
        r = ControlLoop(ad, policy, "hybrid", rec, max_steps=self._n_steps() + 5).run(
            seed, "play-test"
        )
        st = r["status"]
        return {
            "progress": float(st.get("progress", 0.0)),
            "grass": float(st.get("grass_share", 1.0)),
            "reason": r.get("reason"),
        }

    def _test(self, job_id: str, folder: Path) -> None:
        from .games import carracing

        try:
            man = play_manifest(job_id, {}, "FAIL")
            student = carracing.make_policy(folder, man)
            ad = self._adapter()
            base = random.Random(time.time_ns()).randrange(2_000_000, 3_000_000)
            rows = []
            for k in range(self.test_tracks):
                if self._stop.is_set():
                    raise RuntimeError("stopped")
                seed = base + k
                s = self._drive(ad, student(ad), seed)
                self._set(done=2 * k + 1)
                b = self._drive(
                    ad,
                    lambda obs: {
                        "steer": 0.0,
                        **carracing.speed_rule(obs.info["speed"]),
                    },
                    seed,
                )
                self._set(done=2 * k + 2)
                rows.append({"seed": seed, "student": s, "straight": b})
            ad.stop()
            mean = lambda who, key: round(sum(r[who][key] for r in rows) / len(rows), 4)  # noqa: E731
            st = {
                "progress": mean("student", "progress"),
                "grass": mean("student", "grass"),
            }
            bl = {
                "progress": mean("straight", "progress"),
                "grass": mean("straight", "grass"),
            }
            v = verdict(st, bl)
            out = play_manifest(
                job_id, {"student": st, "straight": bl, "tracks": rows}, v
            )
            (folder / "play_manifest.json").write_text(
                json.dumps(out, indent=1), encoding="utf-8"
            )
            self._set(
                phase="tested", verdict=v, student=st, straight=bl, rule=RULE_TEXT
            )
        except Exception as err:  # noqa: BLE001
            self._set(phase="error", error=f"{type(err).__name__}: {err}")


def scan_mine(data_root: Path) -> List[Dict[str, Any]]:
    """The user's own models that passed their play test (``origin: mine``), for ▶ Play."""
    runs = Path(data_root) / "premium" / "runs"
    out: List[Dict[str, Any]] = []
    if not runs.is_dir():
        return out
    for man_path in sorted(runs.glob("*/bundle/play_manifest.json")):
        try:
            man = json.loads(man_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if man.get("schema") != "play-package.v1" or man.get("origin") != "mine":
            continue
        ev = man.get("evidence") or {}
        out.append(
            {
                "folder": str(man_path.parent),
                "job_id": man.get("job_id"),
                "game_id": man.get("game_id"),
                "policy_id": f"mine:{man_path.parent.parent.name}",
                "verdict": ev.get("verdict"),
                "student": ev.get("student"),
                "straight": ev.get("straight"),
            }
        )
    return out
