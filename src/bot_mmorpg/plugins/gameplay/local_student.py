"""A private preview in My models. Only the exact practice-tested pair is eligible."""

from __future__ import annotations

import hashlib
import json
import threading
from concurrent.futures import Future
from pathlib import Path

from .adapter import Observation
from .games.crafter import MAX_STEPS, CrafterAdapter
from .play import PlayPolicy

MODEL = "c31a56b6f07f5c1439372717ca9df7c9c73c2456de7a47a0e410bcfd29bb1b4f"
REPORT = "565d89f906e92433b5b9799423bebbe70da28ff2ebdf5c290a01485c007abdc3"
FOLDER = Path("premium") / "practice" / "crafter-student"
ID = "mine:crafter-student"


def _read(path, digest, *, limit=65536):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError("Missing or invalid practice files")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Practice files changed")
    return json.loads(raw)


def checked_model(directory):
    report = _read(directory / "summary.json", REPORT)
    if report["hashes"]["student"] != MODEL or report["verdict"] != "PASS":
        raise ValueError("This practice model did not pass")
    return _read(directory / "student.json", MODEL)


class PreviewAdapter(CrafterAdapter):
    """Keep the one expensive map generation off the Play and display threads.

    A cancelled generator has no window or controls. One pending map may
    finish and be claimed by the next run of this fixed demo.
    """

    demo_seed = 18501
    _lock = threading.Lock()
    _pending = None

    def __init__(self):
        super().__init__()
        self._cancel = threading.Event()

    def cancel_startup(self):
        self._cancel.set()

    @classmethod
    def _load(cls, future):
        try:
            source = CrafterAdapter("headless")
            source.reset(cls.demo_seed, "play")
            future.set_result(source)
        except Exception as exc:
            future.set_exception(exc)

    def reset(self, seed, challenge):
        if seed != self.demo_seed:
            raise ValueError("This private preview has one demonstration world")
        cls = type(self)
        with cls._lock:
            if cls._pending is None:
                cls._pending = Future()
                threading.Thread(
                    target=self._load, args=(cls._pending,), daemon=True
                ).start()
            future = cls._pending
        while not future.done():
            if self._cancel.wait(0.05):
                return Observation(0, 0)  # No action after loop.cancel().
        if self._cancel.is_set():
            return Observation(0, 0)
        with cls._lock:
            if future is not cls._pending:
                raise RuntimeError("The demo is already running")
            cls._pending = None
        source = future.result()
        self.env, self.image, self.info = source.env, source.image, source.info
        source.env = None
        import pygame

        pygame.display.init()
        self.screen = pygame.display.set_mode((512, 512))
        self.clock = pygame.time.Clock()
        self._show()
        return self.observe()


def register(manager, root):
    from . import neural_preview

    neural_preview.register(manager, root)
    folder = root / FOLDER
    if not folder.is_dir():
        return
    from .crafter_student import Student
    from .packages import _crafter_ready

    try:
        if not _crafter_ready()[0]:
            return
        Student(checked_model(folder))
    except (OSError, ValueError):
        return

    def make(_adapter):
        agent = Student(checked_model(folder))

        def decide(obs):
            return {"move": agent.act(obs.image, obs.info)}

        return decide

    manager.register(
        PlayPolicy(
            policy_id=ID,
            game_id="crafter",
            title="Crafter · Make a wooden pickaxe",
            source="policy",
            evidence=str(folder / "summary.json"),
            adapter_factory=PreviewAdapter,
            policy_factory=make,
            max_steps=MAX_STEPS,
            notes="Local preview. This AI learned its moves in 24 practice worlds.",
        )
    )
