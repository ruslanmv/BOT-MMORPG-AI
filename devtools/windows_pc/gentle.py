"""Keep heavy work gentle on the owner's PC (owner, 2026-12-25: "dont use all resources ... the computer turn off").

The PC lost power twice under our load. Every heavy script calls `begin("what")` first:
  * only ONE heavy job at a time (a second one refuses to start), so game batches and GPU training never overlap;
  * the job and every program it starts may use only THREADS of the CPU's threads, at below-normal priority;
  * it does not start, and it pauses in `rest()`, while the GPU is warm.
`check_size` refuses batches that are too big. The limits can be made smaller with BOTMMO_MAX_THREADS, never larger.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

THREADS = 8  # of 32
MAX_WORLDS = 2
MAX_PLAYERS = 6  # all characters together
GPU_WARM_C = 72
LOCK = Path(tempfile.gettempdir()) / "botmmo-heavy-job.lock"
_held = None


def threads() -> int:
    """How many CPU threads a heavy job may use: at most THREADS and at most a quarter of the machine."""
    want = int(os.environ.get("BOTMMO_MAX_THREADS", THREADS))
    return max(1, min(want, THREADS, max(1, (os.cpu_count() or 4) // 4)))


def check_size(worlds: int = 0, players: int = 0) -> None:
    if worlds > MAX_WORLDS or players > MAX_PLAYERS:
        raise SystemExit(f"too much for this PC: {worlds} worlds, {players} players "
                         f"(limit {MAX_WORLDS} worlds, {MAX_PLAYERS} players; the PC lost power under more)")  # fmt: skip


def gpu_temp() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=10).stdout  # fmt: skip
        return int(
            float(out.split()[0].strip(","))
        )  # some drivers answer "49.02", not "49"
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def power() -> tuple:
    """(plugged in, battery %) of this PC; None where Windows does not say."""
    if os.name != "nt":
        return None, None
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                    ("saver", ctypes.c_byte), ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]  # fmt: skip

    st = Status()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
        return None, None
    return ({0: False, 1: True}.get(st.ac), st.percent if st.percent <= 100 else None)


def unsafe(plugged, percent, lowest: int = 75) -> str | None:
    """Why heavy work must stop now. A battery that drains although it is plugged in means the charger cannot keep up,
    which is one way a PC goes off without warning."""
    if plugged is False:
        return "the PC is not plugged in"
    if percent is not None and percent < lowest:
        return f"the battery fell to {percent}% although the PC is plugged in"
    return None


def first_thread(n: int) -> int:
    """Where our CPU threads begin. BOTMMO_FIRST_THREAD=16 puts the work on the small, cooler cores of an i9-14900HX: on
    2026-12-26 Windows had logged processor errors on two of its big cores, which our threads 0-7 were using."""
    first = int(os.environ.get("BOTMMO_FIRST_THREAD", 0))
    return first if 0 <= first <= (os.cpu_count() or n) - n else 0


def warm_mark() -> int:
    """From which GPU temperature we pause. BOTMMO_GPU_WARM_C can only make it lower."""
    return min(GPU_WARM_C, int(os.environ.get("BOTMMO_GPU_WARM_C", GPU_WARM_C)))


def limit_this_process() -> int:
    """Pin this process to a few CPU threads at below-normal priority; programs it starts inherit both."""
    n = threads()
    if os.name == "nt":
        import ctypes

        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        me = ctypes.c_void_p(k.GetCurrentProcess())
        k.SetPriorityClass(me, 0x4000)  # below normal
        if not k.SetProcessAffinityMask(
            me, ctypes.c_size_t(((1 << n) - 1) << first_thread(n))
        ):
            raise SystemExit(
                "could not limit the CPU use, so the heavy job does not start"
            )
    elif hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, set(sorted(os.sched_getaffinity(0))[:n]))
        os.nice(5)
    return n


def begin(what: str, servers: bool = False) -> int:
    """Start a heavy job, or refuse. Game servers (`servers=True`) only get the CPU limit: a batch needs them running."""
    global _held
    n = limit_this_process()
    if servers or os.environ.get("BOTMMO_HEAVY_CHILD") == "1":
        return n
    f = open(LOCK, "a+", encoding="utf-8")
    try:
        if os.name == "nt":
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise SystemExit(
            f"another heavy job is running on this PC: {what} waits for its turn"
        ) from None
    _held = f  # released by the system when this process ends, also after a crash
    os.environ["BOTMMO_HEAVY_CHILD"] = "1"
    if gpu_temp() is None:
        print(
            "note: the GPU temperature cannot be read, so the warm-GPU pause is off",
            file=sys.stderr,
            flush=True,
        )
    rest()
    return n


def on_owner_pc(what: str, parallel: int, most: int) -> int:
    """For scripts that also run on the cloud machine: on the Windows PC take the limits and at most `most` games at
    once; anywhere else change nothing. Returns how many games may run together."""
    if os.name != "nt":
        return parallel
    begin(what)
    if parallel > most:
        print(
            f"{what}: {most} games at once instead of {parallel} (gentle on this PC)",
            file=sys.stderr,
            flush=True,
        )
    return min(parallel, most)


class Breather:
    """Call it once per training step: it rests ``ratio`` times as long as the step worked, so the GPU works about a
    third of the time however heavy a step is. A fixed 0.05 s was too little: 93 W and 71 C within 30 s (2026-12-25).
    Every ``look`` steps it also checks the heat: only between epochs was too rare, the GPU reached 79 C."""

    def __init__(self, ratio: float = 2.0, longest_s: float = 3.0, look: int = 5):
        self.ratio, self.longest_s, self.since = ratio, longest_s, time.perf_counter()
        self.look, self.n = look, 0

    def __call__(self) -> float:
        s = max(
            0.05, min(self.longest_s, self.ratio * (time.perf_counter() - self.since))
        )
        time.sleep(s)
        self.n += 1
        if self.n % self.look == 0:
            rest()
        self.since = time.perf_counter()
        return s


def rest(warm: int | None = None, longest_s: float = 600) -> None:
    """Wait while the GPU is warm; give up (stop the job) when it does not cool down."""
    t0 = time.time()
    warm = warm_mark() if warm is None else warm
    until = warm
    while (t := gpu_temp()) is not None and t >= until:
        until = (
            warm - 10
        )  # once warm, cool down properly instead of going on one degree later
        if time.time() - t0 > longest_s:
            raise SystemExit(f"stopped: the GPU stays at {t} C")
        print(f"pausing: GPU at {t} C", file=sys.stderr, flush=True)
        time.sleep(20)
