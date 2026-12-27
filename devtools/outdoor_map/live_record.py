"""Record a game window into the outdoor-map format (recording.py): minimap and scene crops only, five a second.

    python devtools/outdoor_map/live_record.py --exe GenshinImpact.exe --calibration <calibration.json> --seconds 40 --out <folder>

Films only the game window (ffmpeg gfxcapture, no administrator needed), cuts the confirmed minimap circle and a small
scene picture from every full picture at once and throws the full picture away. Nothing else is kept; the folder stays
on this PC. It presses nothing.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "pc_control")]
import calibrate  # noqa: E402
import recording  # noqa: E402


def record(
    exe: str, cal: calibrate.Calibration, seconds: float, hz: float = 5.0, stop=None
) -> list:
    """``stop``: a file; when it appears the recording ends at once and keeps what it has."""
    import control

    w = control._find(exe)
    _, _, cw, ch = control.client_rect(w["hwnd"])
    W, H = int(cal.frame[0]), int(cal.frame[1])
    if (cw, ch) != (W, H):
        raise calibrate.NotUsable(
            f"the window is {cw}x{ch}, the calibration is for {W}x{H}"
        )
    src = f"gfxcapture=hwnd={w['hwnd']}:capture_cursor=0:max_framerate={int(hz)},hwdownload,format=bgra,scale={W}:{H},format=bgr24"
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-v", "error", "-filter_complex", src, "-t", str(seconds), "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # fmt: skip
    gate, frames, size, t0 = recording.FrameGate(), [], W * H * 3, None
    while len(raw := p.stdout.read(size)) == size:
        now = time.perf_counter()
        t0 = now if t0 is None else t0
        full = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
        f = gate.check(now - t0, full)
        if f.reason == "ok":
            f.map = cal.crop(full)
            f.scene = cv2.resize(full, (160, 90), interpolation=cv2.INTER_AREA)
        frames.append(f)
        if stop is not None and Path(stop).exists():
            break
    p.kill()
    p.wait()
    return frames


class Stream:
    """One continuous picture stream of the game window (10 a second): ``latest()`` gives the newest full picture at once,
    and the confirmed crops of every picture are kept for the map (2026-12-27: one screenshot program per step cost
    about 0.7 s each)."""

    def __init__(
        self,
        exe: str,
        cal: calibrate.Calibration,
        hz: float = 10.0,
        keep_every: int = 2,
    ):
        import threading

        import control

        w = control._find(exe)
        self.W, self.H = int(cal.frame[0]), int(cal.frame[1])
        src = f"gfxcapture=hwnd={w['hwnd']}:capture_cursor=0:max_framerate={int(hz)},hwdownload,format=bgra,scale={self.W}:{self.H},format=bgr24"
        self.p = subprocess.Popen(["ffmpeg", "-hide_banner", "-v", "error", "-filter_complex", src, "-f", "rawvideo", "-"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)  # fmt: skip
        self.cal, self.keep_every, self.frames, self.gate = (
            cal,
            keep_every,
            [],
            recording.FrameGate(),
        )
        self._latest, self._n, self._t0, self._lock = None, 0, None, threading.Lock()
        self._new = threading.Event()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        size = self.W * self.H * 3
        while len(raw := self.p.stdout.read(size)) == size:
            now = time.perf_counter()
            self._t0 = now if self._t0 is None else self._t0
            full = np.frombuffer(raw, np.uint8).reshape(self.H, self.W, 3)
            with self._lock:
                self._latest, self._n = full, self._n + 1
            self._new.set()
            if self._n % self.keep_every == 0:
                f = self.gate.check(now - self._t0, full)
                if f.reason == "ok":
                    f.map = self.cal.crop(full)
                    f.scene = cv2.resize(full, (160, 90), interpolation=cv2.INTER_AREA)
                self.frames.append(f)

    def latest(self, fresh: bool = True, timeout: float = 3.0):
        """The newest picture; ``fresh`` waits for one taken after this call (never an old one)."""
        if fresh:
            self._new.clear()
            if not self._new.wait(timeout):
                raise RuntimeError("no new picture from the game window")
        with self._lock:
            return None if self._latest is None else self._latest.copy()

    def close(self, out=None, layout=""):
        self.p.kill()
        if out is not None and self.frames:
            return recording.save(
                out, self.frames, events={}, layout=layout, source="explorer stream"
            )
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", default="GenshinImpact.exe")
    ap.add_argument("--calibration", required=True)
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument(
        "--events", default="{}", help="JSON: marks and levels a person adds"
    )
    a = ap.parse_args(argv)
    cal = calibrate.Calibration.load(a.calibration)
    cal.confirmed = True  # loading a saved calibration means the player confirmed it
    frames = record(a.exe, cal, a.seconds, stop=a.out.with_name(a.out.name + ".stop"))
    m = recording.save(
        a.out,
        frames,
        events=json.loads(a.events),
        layout=cal.layout,
        source=f"live {a.exe}",
    )
    print(json.dumps({**m, "ok": sum(f.reason == "ok" for f in frames)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
