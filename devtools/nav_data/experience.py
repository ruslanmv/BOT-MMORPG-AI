"""The experience recorder: what she saw, what the engine decided, and, a moment later, what came of it. For training a small fast student.

    drive_explore.py ... --experience                 # writes <run folder>/experience/, off unless asked for
    d = Experience(out); d.look(...); d.event(now, "let_go"); d.cut(now); d.close()

One look = one line in ``experience.jsonl``, a small picture and the small map (JPEG). About three a second, as often as the engine decides: ten a
second would be nearly the same picture ten times. It only watches: nothing it does reaches the keys, and an error in it ends the recorder, not the walk.

The answer is written with hindsight when the run ends, so the student does not copy the teacher's mistakes:
  good      she got at least 3.5 map pixels that way within 3 s, no let-go, no health lost
  bad       she let go of a rock, stood still or lost health within 3 s
  unclear   turned away, too short, jumped, lost: not for training
``better``: for a bad look, the way that was good soon after (10 s) from nearly the same place (4 map pixels). A correction without a person.
Ways are also given from her view (``rel``: 0 = ahead, 90 = right), because a picture knows no north.

Private: only in a folder under .dev-data. Pictures of a game stay on the PC."""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

VIEW, MAP = (224, 128), (96, 96)
AHEAD_S, GOOD_PX, STOOD_PX, SAME_WAY = 3.0, 3.5, 0.6, 30
BETTER_S, BETTER_PX, HURT = 10.0, 4.0, 0.05
GAP_S = 2.0  # a longer pause between two looks: what came after says nothing about before
EVENTS = {"let_go", "hurt", "cut"}


def turn(a, b) -> float:
    return (a - b + 180) % 360 - 180


def judged(rows, events=()) -> list:
    """The rows with ``result`` and, for a bad one, ``better``. ``events``: [(t, "let_go" | "hurt" | "cut")]; a cut is a jump, a menu, a lost place."""
    rows = [dict(r) for r in rows]
    for i, r in enumerate(rows):
        end, seen, last = r["t"] + AHEAD_S, [], r["t"]
        stop = min((t for t, what in events if what == "cut" and t >= r["t"]), default=math.inf)  # fmt: skip
        for q in rows[i + 1 :]:
            if q["t"] > min(end, stop) or q["t"] - last > GAP_S:
                break
            last = q["t"]
            seen.append(q)
        let_go = any(what == "let_go" and r["t"] <= t <= min(end, stop) for t, what in events)  # fmt: skip
        hit = any(what == "hurt" and r["t"] <= t <= min(end, stop) for t, what in events)  # fmt: skip
        hurt = hit or r.get("health") is not None and any(q.get("health") is not None and r["health"] - q["health"] > HURT for q in seen)  # fmt: skip
        a = math.radians(r["way"])
        along = max(((q["at"][0] - r["at"][0]) * math.sin(a) - (q["at"][1] - r["at"][1]) * math.cos(a) for q in seen), default=0.0)  # fmt: skip
        held = [q for q in seen if abs(turn(q["way"], r["way"])) <= SAME_WAY]
        whole = last - r["t"] >= AHEAD_S - 0.5
        if let_go or hurt:
            r["result"] = "bad"
        elif along >= GOOD_PX:
            r["result"] = "good"
        elif whole and len(held) == len(seen) and max(math.dist(q["at"], r["at"]) for q in seen) <= STOOD_PX:  # fmt: skip
            r["result"] = "bad"
        else:
            r["result"] = "unclear"
        r["why"] = "let_go" if let_go else "hurt" if hurt else "stood" if r["result"] == "bad" else ""  # fmt: skip
    cuts = [t for t, what in events if what == "cut"]
    for i, r in enumerate(rows):
        if r["result"] != "bad":
            continue
        for q in rows[i + 1 :]:
            if q["t"] - r["t"] > BETTER_S or any(r["t"] <= t <= q["t"] for t in cuts):
                break
            if q["result"] == "good" and math.dist(q["at"], r["at"]) <= BETTER_PX and abs(turn(q["way"], r["way"])) > SAME_WAY:  # fmt: skip
                r["better"] = q["way"]
                r["better_rel"] = round(turn(q["way"], r["cam"]))
                break
    return rows


class Experience:
    def __init__(self, out):
        self.out = Path(out).resolve()
        if ".dev-data" not in self.out.parts:
            raise ValueError("game pictures are private: the folder must be under .dev-data")  # fmt: skip
        if (self.out / "experience.jsonl").exists():
            raise ValueError("this folder already holds a recording")
        (self.out / "view").mkdir(parents=True, exist_ok=True)
        (self.out / "map").mkdir(exist_ok=True)
        self.rows, self.events, self.error = [], [], ""

    def look(self, now, full, crop, cam, pos, way, keys, **more) -> None:
        """After the key was sent. ``cam``: the corrected way the camera looks. ``more``: plain numbers and words (health, target, detect, ...)."""
        if self.error or way is None:
            return
        try:
            n = f"{len(self.rows):06d}.jpg"
            ok = cv2.imwrite(str(self.out / "view" / n), cv2.resize(full, VIEW, interpolation=cv2.INTER_AREA))  # fmt: skip
            ok = ok and cv2.imwrite(str(self.out / "map" / n), cv2.resize(crop, MAP, interpolation=cv2.INTER_AREA))  # fmt: skip
            if not ok:
                raise OSError("a picture could not be written")
            at = [round(float(v), 2) for v in np.asarray(pos, float)]
            row = {"n": n, "t": round(float(now), 2), "way": round(float(way)) % 360, "cam": round(float(cam)) % 360, "rel": round(turn(way, cam)), "keys": keys, "at": at, "who": "engine"} | more  # fmt: skip
            json.dumps(row)
            self.rows.append(row)
        except Exception as e:  # noqa: BLE001 - a full disk must never stop her in the middle of a walk
            self.error = f"{type(e).__name__}: {e}"

    def event(self, now, what: str) -> None:
        if what not in EVENTS:
            raise ValueError(what)
        self.events.append((round(float(now), 2), what))

    def cut(self, now) -> None:
        self.event(now, "cut")

    def close(self) -> dict:
        """Counts only, for the run's summary."""
        try:
            rows = judged(self.rows, self.events)
            (self.out / "experience.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")  # fmt: skip
        except Exception as e:  # noqa: BLE001 - the run's own summary is worth more
            return {"looks": len(self.rows), "error": f"{type(e).__name__}: {e}"}
        n = Counter(r["result"] for r in rows)
        say = {"looks": len(rows), "good": n["good"], "bad": n["bad"], "unclear": n["unclear"], "corrected": sum("better" in r for r in rows)}  # fmt: skip
        return say | ({"error": self.error} if self.error else {})
