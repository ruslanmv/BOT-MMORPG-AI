"""Read the level written over an enemy's health bar ("Lv. 10") while the explorer goes on walking.

One reading takes about 1.5 seconds on the PC, so a second small program with RapidOCR does it (its own environment,
``.dev-data/venv-ocr``). A level counts only when two readings agree. Without that environment every level is unknown.
Up to 40 crops with their readings are kept in the run folder, so that a person can check them. Nothing leaves the PC.
"""

from __future__ import annotations

import json
import re
import struct
import subprocess
import sys
import threading
from pathlib import Path

OCR = Path(__file__).resolve().parents[2] / ".dev-data" / "venv-ocr"
FRESH_S, SURE = 20.0, 0.8


def parse(text) -> int | None:
    m = re.fullmatch(r"\s*[lLI1|][vVyY]\s*[.,:]?\s*(\d{1,3})\s*", str(text))
    n = int(m[1]) if m else 0
    return n if 1 <= n <= 120 else None


def crop(full, bar):
    """The strip with the text, right over the bar (x0, y0, x1, y1 as shares of the picture)."""
    h, w = full.shape[:2]
    x0, y0, x1, _ = bar
    return full[max(0, int((y0 - 0.045) * h)) : max(1, int((y0 - 0.002) * h)), max(0, int((x0 - 0.03) * w)) : int((x1 + 0.03) * w)]


def python(venv=OCR):
    return next((p for p in (venv / "Scripts" / "python.exe", venv / "bin" / "python") if p.exists()), None)


class Reader:
    def __init__(self, out=None, command=None, keep: int = 40):
        exe = python()
        command = command or ([str(exe), str(Path(__file__).resolve()), "--serve"] if exe else None)
        self.p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) if command else None
        self.out, self.keep, self.busy, self.read, self.n = Path(out) if out else None, keep, False, [], 0

    def look(self, now: float, full, bars) -> None:
        """Hands the biggest bar to the reader when that is free. Never waits."""
        if self.p is None or self.busy or not bars:
            return
        import cv2

        part = crop(full, max(bars, key=lambda b: b[2] - b[0]))
        if part.size == 0:
            return
        self.busy = True
        threading.Thread(target=self._ask, args=(now, cv2.imencode(".png", part)[1].tobytes()), daemon=True).start()

    def _ask(self, now, png) -> None:
        try:
            self.p.stdin.write(struct.pack(">I", len(png)) + png)
            self.p.stdin.flush()
            said = json.loads(self.p.stdout.readline())
            level = next((n for t, c in said if c >= SURE and (n := parse(t)) is not None), None)
            self.read = self.read[-9:] + [(now, level)]
            if self.out and self.n < self.keep:
                self.n += 1
                self.out.mkdir(parents=True, exist_ok=True)
                (self.out / f"{self.n:02d}-{level or 'none'}.png").write_bytes(png)
        except (OSError, ValueError, TypeError):
            self.p = None  # no reader any more: every level is unknown
        self.busy = False

    def level(self, now: float, since: float = float("-inf")) -> int | None:
        """The highest level that was read twice in the last 20 seconds, and not before ``since`` (same clock as ``look``)."""
        new = [n for t, n in self.read if n is not None and now - t <= FRESH_S and t >= since]
        return max((n for n in new if new.count(n) >= 2), default=None)

    def close(self) -> None:
        if self.p is not None:
            self.p.kill()  # only the program started above
            self.p = None


def serve() -> None:
    import cv2
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR

    ocr = RapidOCR(intra_op_num_threads=1)
    while len(head := sys.stdin.buffer.read(4)) == 4:
        im = cv2.imdecode(np.frombuffer(sys.stdin.buffer.read(struct.unpack(">I", head)[0]), np.uint8), cv2.IMREAD_COLOR)
        rows, _ = ocr(cv2.resize(im, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC), use_cls=False)
        print(json.dumps([[r[1], float(r[2])] for r in rows or []]), flush=True)


if __name__ == "__main__":
    serve() if sys.argv[1:] == ["--serve"] else sys.exit(__doc__)
