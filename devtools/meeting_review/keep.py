"""Pictures of each meeting with an enemy, so that a person can judge it later (README.md). Presses no key, decides nothing.

    keep = Keeper(".dev-data/meetings", run="2026-12-28-1")
    keep.look(now, full, mode, only_watching, why)      # every look, right after survival mode has judged; mode: its word
    keep.close()                                        # at the end of the run

One folder per meeting: 1.jpg .. 5.jpg and meeting.json. A meeting ends after 8 quiet seconds, so one enemy that comes and goes counts once.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2

SIZE, QUIET_S, BEFORE_S = (960, 540), 8.0, 1.0
AFTER_S = (
    0.0,
    1.5,
    4.0,
)  # pictures from the start of the meeting; one more at the first "fight"


class Keeper:
    def __init__(self, out, run: str):
        self.out, self.run = Path(out).resolve(), "".join(c if c.isalnum() or c in "-_" else "-" for c in run)  # fmt: skip
        if ".dev-data" not in self.out.parts:
            raise ValueError("game pictures are private: the folder must be under .dev-data")  # fmt: skip
        self.before, self.now, self.n = [], None, 0

    def look(self, now: float, full, mode: str, only_watching: bool, why: str = "") -> None:  # fmt: skip
        m = self.now
        if m is None and mode == "explore":
            if not self.before or now - self.before[-1][0] >= BEFORE_S / 2:
                self.before = [b for b in self.before if now - b[0] <= 2 * BEFORE_S] + [(now, self._small(full))]  # fmt: skip
            return
        if m is None:
            self.n += 1
            m = self.now = {"start": now, "last": now, "fight": False, "watch": True, "said": [], "pics": [], "todo": list(AFTER_S)}  # fmt: skip
            old = [b for b in self.before if now - b[0] >= BEFORE_S / 2]
            m["pics"] += [(b[0] - now, b[1]) for b in old[-1:]]
            self.before = []
        if mode != "explore":
            m["last"] = now
            m["watch"] &= bool(only_watching)
            if not m["said"] or m["said"][-1]["mode"] != mode:
                m["said"].append({"s": round(now - m["start"], 1), "mode": mode, "why": why})  # fmt: skip
        first_fight = mode == "fight" and not m["fight"]
        m["fight"] |= mode == "fight"
        if first_fight or (m["todo"] and now - m["start"] >= m["todo"][0]):
            while m["todo"] and now - m["start"] >= m["todo"][0]:
                m["todo"].pop(0)
            m["pics"].append((now - m["start"], self._small(full)))
        if now - m["last"] >= QUIET_S:
            self._write()

    def close(self) -> int:
        if self.now:
            self._write()
        return self.n

    @staticmethod
    def _small(full):
        return cv2.imencode(".jpg", cv2.resize(full, SIZE, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()  # fmt: skip

    def _write(self) -> None:
        m, self.now = self.now, None
        name = f"{self.run}-{self.n:03d}"
        d = self.out / name
        while d.exists():  # the same run name again: never over an older meeting
            name += "b"
            d = self.out / name
        d.mkdir(parents=True)
        for i, (_, jpg) in enumerate(m["pics"], 1):
            (d / f"{i}.jpg").write_bytes(jpg)
        row = {"meeting": name, "only_watching": m["watch"], "would_fight": m["fight"], "said": m["said"],
               "pictures": [round(s, 1) for s, _ in m["pics"]]}  # fmt: skip
        (d / "meeting.json").write_text(json.dumps(row), encoding="utf-8")
