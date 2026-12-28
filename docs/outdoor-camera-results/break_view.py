"""Made-up cases that try to break memory.View (needs a checkout with View): python break_view.py [proposed]

A bright cone of 90 degrees turns with the camera; a bright patch of ground ("glare") stays where it is. One look is 0.3 s, a turn every
3 s. ``wrong``: share of looks more than 60 degrees off; ``longest``: the longest wrong stretch in seconds. Nothing here is a game picture."""

import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "devtools" / "outdoor_map"))  # fmt: skip
import memory  # noqa: E402

AT = np.arange(120) * 3.0


def apart(a, b):
    return (a - b + 180) % 360 - 180


def light(cam, spots, rng):
    """heading_scores of a made-up small map: the cone at 1.0, each spot (direction, strength); 90 degree window over 90 degree patches."""
    s = np.clip(1 - np.abs(apart(AT, cam)) / 90, 0, None)
    for where, strength in spots:
        s = s + strength * np.clip(1 - np.abs(apart(AT, where)) / 90, 0, None)
    return s - np.median(s) + rng.normal(0, 0.01, 120)


def run(View, turns, spots, first=0.0, hand=None, wall=None, pieces=True, seconds=60, seed=0):  # fmt: skip
    """``turns``: degrees of each turn in order; ``spots(t)``; ``hand``: (time, degrees) nobody reports; ``wall(t)``: degrees she slides off."""
    rng, v, cam, wrong, now, longest = np.random.default_rng(seed), View(), first, 0, 0, 0  # fmt: skip
    looks = int(seconds / 0.3)
    for i in range(looks):
        t = i * 0.3
        if i and i % 10 == 0:
            d = turns[(i // 10 - 1) % len(turns)]
            cam = (cam + d) % 360
            v.turned(d)
        if hand and abs(t - hand[0]) < 0.15:
            cam = (cam + hand[1]) % 360
        read = v.see(light(cam, spots(t), rng))
        if (
            pieces and i % 10 == 7
        ):  # a straight piece was walked: W leads where the camera looks, or along a wall
            v.walked(0, (cam + (wall(t) if wall else 0)) % 360)
            read = v.cam
        bad = abs(apart(read, cam)) > 60
        wrong, now = wrong + bad, now + 1 if bad else 0
        longest = max(longest, now)
    return {"wrong": round(wrong / looks, 2), "longest_s": round(longest * 0.3, 1)}


CASES = {
    "nothing special": dict(turns=[45, -90, 45, 135], spots=lambda t: []),
    "glare that stays, turns of 45": dict(turns=[45, 45, 45, -45, -45, -45], spots=lambda t: [(0, 1.3)]),
    "the same, she walks no straight piece": dict(turns=[45, 45, 45, -45, -45, -45], spots=lambda t: [(0, 1.3)], pieces=False),
    "first reading wrong, no straight piece": dict(turns=[90, 45, 90, -45], spots=lambda t: [(180, 1.4)] if t < 1 else [], pieces=False),
    "turned by hand 150, no straight piece": dict(turns=[90, 45, 90, -45], spots=lambda t: [], hand=(10, 150), pieces=False),
    "turned by hand 150, then straight pieces": dict(turns=[90, 45, 90, -45], spots=lambda t: [], hand=(10, 150)),
    "slides along a wall, 80 degrees off, glare there": dict(turns=[0], spots=lambda t: [(80, 0.6)], wall=lambda t: 80 if 10 < t < 14 else 0),
    "slides along a wall, 80 degrees off, plain ground": dict(turns=[0], spots=lambda t: [], wall=lambda t: 80 if 10 < t < 14 else 0),
    "the game ignores one turn of 90 it was told, no straight piece": dict(turns=[90, 45, 90, -45], spots=lambda t: [], hand=(9, -90), pieces=False),
    "the same, then straight pieces": dict(turns=[90, 45, 90, -45], spots=lambda t: [], hand=(9, -90)),
    "glare opposite for 5 of 12 s (live run)": dict(turns=[45, -90, 135], spots=lambda t: [(200, 1.3)] if t % 12 > 7 else []),
}  # fmt: skip


class Proposed(memory.View):
    """The same, and: what did not move although the camera turned is ground, not the cone; and the looks that say otherwise turn with it."""

    def __init__(self):
        super().__init__()
        self.raw, self.asked, self.ground = None, 0.0, None

    def turned(self, degrees):
        super().turned(degrees)
        self.other = [(o + degrees) % 360 for o in self.other]
        self.asked += degrees

    def forget(self):
        super().forget()
        self.asked, self.ground = 0.0, None

    def see(self, scores):
        at = np.arange(len(scores)) * 360.0 / len(scores)
        raw, before = float(at[int(np.argmax(scores))]), self.raw
        if before is not None and abs(self.asked) >= 25:
            stayed = abs(apart(raw, before)) <= 12 and abs(apart(self.asked, 0)) >= 25
            self.ground = raw if stayed else None
        self.raw, self.asked = raw, 0.0
        if self.cam is not None and self.ground is not None and abs(apart(raw, self.ground)) <= 15 and 20 < abs(apart(raw, self.cam)):  # fmt: skip
            self.scores = np.asarray(scores, float)
            self.jumps += 1
            self.other = [o for o in self.other if abs(apart(o, raw)) <= 30][-self.LOOKS :] + [raw]  # fmt: skip
            if len(self.other) < self.LOOKS:
                return round(self.cam) % 360  # the turns are known well: count on them
            self.cam, self.other, self.ground = raw, [], None
            return round(raw)
        return super().see(scores)


def main(View=memory.View):
    for name, case in CASES.items():
        r = [run(View, seed=k, **case) for k in range(5)]
        print(json.dumps({"case": name, "wrong": round(float(np.mean([x["wrong"] for x in r])), 2), "longest_s": max(x["longest_s"] for x in r)}))  # fmt: skip


if __name__ == "__main__":
    main(Proposed if sys.argv[1:] == ["proposed"] else memory.View)
