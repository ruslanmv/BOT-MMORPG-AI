"""From the model's numbers to key presses. The check on held-out play and ▶ Play use this same code.

A picture model says how likely each key is right now. Two kinds of keys need two kinds of decisions:

* **held keys** (walking, Shift): on above one threshold, off below a lower one, so a key doesn't flicker;
* **tapped keys** (skills, Tab, E): a player presses a skill once a second or two, so "more likely than not in this
  tenth of a second" is never true and a plain 0.5 threshold never presses it. Here the chances add up: the AI
  presses when they reach one whole press, which is as often as the player would have pressed in this situation.

Thresholds come from the validation part of the recording, never from the test part. A key the player used too rarely
to learn has no rule and is never pressed.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np

FPS = 10
ALWAYS_HELD = {"W", "A", "S", "D", "Up", "Down", "Left", "Right", "Shift", "Ctrl", "Alt",
               "move_forward", "move_backward", "move_left", "move_right"}  # fmt: skip
TOLERANCE = 5  # a tap within half a second of the player's is "at the right moment"
MIN_GAP = 2  # never tap the same key faster than every 0.2 s
QUIET = 5  # after half a second below the floor the moment has passed
Run = Tuple[int, int]  # start, end (excluded) of pictures that follow each other


class Decider:
    """Feed it the chances of every key, picture after picture; it answers which keys to hold and which to tap."""

    def __init__(
        self, names: Sequence[str], policy: Dict[str, Optional[Dict[str, Any]]]
    ):
        self.names = list(names)
        self.rules = [policy.get(n) for n in self.names]
        self.reset()

    def reset(self) -> None:
        n = len(self.names)
        self.held: Set[str] = set()
        self._sum = [0.5] * n
        self._quiet = [0] * n
        self._since = [10_000] * n

    def step(self, probs: Sequence[float]) -> Tuple[Set[str], List[str]]:
        taps: List[str] = []
        for i, (name, r) in enumerate(zip(self.names, self.rules)):
            if r is None:
                continue
            p = float(probs[i])
            if r["kind"] == "hold":
                if p >= (r["off"] if name in self.held else r["on"]):
                    self.held.add(name)
                else:
                    self.held.discard(name)
                continue
            self._since[i] += 1
            if p >= r["on"]:
                self._quiet[i] = 0
                self._sum[i] += p * r.get("gain", 1.0)
                if self._sum[i] >= 1.0 and self._since[i] >= MIN_GAP:
                    taps.append(name)
                    self._since[i] = 0
                    self._sum[i] = min(self._sum[i] - 1.0, 0.5)
            else:
                self._quiet[i] += 1
                if self._quiet[i] >= QUIET:
                    self._sum[i] = 0.5
        return set(self.held), taps


# --------------------------------------------------------------------------- one key at a time, fast enough to tune


def _hold_track(p: np.ndarray, on: float, off: float, runs: Iterable[Run]) -> np.ndarray:  # fmt: skip
    out = np.zeros(len(p), bool)
    for a, b in runs:
        state = False
        for i in range(a, b):
            state = p[i] >= (off if state else on)
            out[i] = state
    return out


def _tap_track(
    p: np.ndarray, rule: Dict[str, Any], runs: Iterable[Run]
) -> List[List[int]]:
    """Pictures at which the Decider taps, per run."""
    out = []
    for a, b in runs:
        d, hits = Decider(["k"], {"k": rule}), []
        for i in range(a, b):
            if d.step([p[i]])[1]:
                hits.append(i)
        out.append(hits)
    return out


def match_events(true: Sequence[int], got: Sequence[int], tol: int = TOLERANCE) -> int:
    """How many taps came at the right moment: each of the player's taps counts for one of the AI's at most."""
    hits, j = 0, 0
    for t in true:
        while j < len(got) and got[j] < t - tol:
            j += 1
        if j < len(got) and got[j] <= t + tol:
            hits, j = hits + 1, j + 1
    return hits


def f1(tp: float, n_true: float, n_got: float) -> float:
    return float(2 * tp / (n_true + n_got)) if n_true + n_got else 0.0


def tap_score(p, presses, rule, runs) -> Dict[str, Any]:
    you = ai = hits = 0
    for (a, b), got in zip(runs, _tap_track(p, rule, runs)):
        true = [a + int(i) for i in np.flatnonzero(presses[a:b])]
        you, ai, hits = you + len(true), ai + len(got), hits + match_events(true, got)
    return {"you": you, "ai": ai, "right": hits, "f1": round(f1(hits, you, ai), 4)}


def hold_score(p, held, rule, runs) -> Dict[str, Any]:
    got = _hold_track(p, rule["on"], rule["off"], runs)
    t = held.astype(bool)
    both = int((got & t).sum())
    return {
        "you": int(t.sum()),
        "ai": int(got.sum()),
        "right": both,
        "f1": round(f1(both, t.sum(), got.sum()), 4),
    }


LONG = 4  # from 0.4 s on, a key was held, not tapped
DRAG = 12  # a mouse button with this much movement (counts) turned the camera, however short: not a click
HELD = ":hold"  # "RMB" is the click, "RMB:hold" the same button held down (when a player uses both)


def split_use(held: np.ndarray, presses: np.ndarray, runs: Iterable[Run],
              moved: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray, int, int]:  # fmt: skip
    """One key's use -> (pictures it was held down, short presses, how many holds, how many short presses).
    ``moved``: for a mouse button, how far the mouse went in each moment."""
    long = np.zeros(len(held), np.uint8)
    short = np.zeros(len(held), np.uint8)
    n_long = n_short = 0
    for a, b in runs:
        d = np.diff(np.concatenate([[0], (held[a:b] > 0).astype(np.int8), [0]]))
        for i, j in zip(np.flatnonzero(d == 1) + a, np.flatnonzero(d == -1) + a):
            hits = presses[i:j] > 0
            dragged = moved is not None and moved[i:j].sum() >= DRAG
            if dragged or (j - i >= LONG and hits.sum() < 0.4 * (j - i)):
                long[i:j], n_long = 1, n_long + 1
            else:  # a tap, or the same key tapped again and again
                short[i:j] = hits
                short[i] = 1
                n_short += int(short[i:j].sum())
    return long, short, n_long, n_short


def uses(name: str, held: np.ndarray, presses: np.ndarray, runs: Sequence[Run], min_taps: int, min_held: int,
         moved: Optional[np.ndarray] = None) -> List[Tuple[str, str]]:  # fmt: skip
    """What there is to learn about a key: [(output name, "hold" or "tap")], empty when it was used too rarely."""
    if name in ALWAYS_HELD:
        return [(name, "hold")] if held.sum() >= min_held else []
    long, short, n_long, n_short = split_use(held, presses, runs, moved)
    can_hold, can_tap = long.sum() >= min_held, n_short >= min_taps
    both = min(n_long, n_short) >= 0.15 * max(n_long + n_short, 1)
    if can_hold and can_tap and both:
        return [(name, "tap"), (name + HELD, "hold")]
    if n_long > n_short:
        return [(name, "hold")] if held.sum() >= min_held else []
    return [(name, "tap")] if n_short >= min_taps else []


def kind_of(name: str, held: np.ndarray, runs: Iterable[Run]) -> str:
    """Held or tapped, from how the player used the key: more than about 0.3 s on is held."""
    if name in ALWAYS_HELD:
        return "hold"
    lengths = []
    for a, b in runs:
        x = np.concatenate([[0], held[a:b].astype(np.int8), [0]])
        d = np.diff(x)
        lengths += (np.flatnonzero(d == -1) - np.flatnonzero(d == 1)).tolist()
    return "hold" if lengths and float(np.median(lengths)) > 3 else "tap"


def best_threshold(p: np.ndarray, truth: np.ndarray, default: float = 0.3) -> float:
    """The threshold with the best F1 picture by picture (exact, over every value)."""
    t = truth.astype(bool)
    if t.sum() < 3:
        return default
    order = np.argsort(-p, kind="stable")
    tp = np.cumsum(t[order])
    score = 2 * tp / (np.arange(1, len(p) + 1) + t.sum())
    k = int(np.argmax(score))
    hi, lo = p[order[k]], p[order[k + 1]] if k + 1 < len(p) else 0.0
    return float(np.clip((hi + lo) / 2, 1e-4, 0.999))


def fit_policy(names: Sequence[str], probs: np.ndarray, held: np.ndarray, presses: np.ndarray, kinds: Dict[str, str],
               runs: Sequence[Run], learned: Optional[Set[str]] = None) -> Dict[str, Optional[Dict[str, Any]]]:  # fmt: skip
    """A rule for every key, tuned on the validation pictures. Keys not in ``learned`` get None: never pressed."""
    policy: Dict[str, Optional[Dict[str, Any]]] = {}
    for i, name in enumerate(names):
        if learned is not None and name not in learned:
            policy[name] = None
            continue
        p, kind = probs[:, i].astype(np.float64), kinds[name]
        if kind == "hold":
            thr = best_threshold(p, held[:, i])
            best = {"kind": "hold", "thr": thr, "on": thr, "off": 0.6 * thr}
            top = hold_score(p, held[:, i], best, runs)["f1"]
            for on in np.clip(np.array([0.6, 0.8, 1.25, 1.6]) * thr, 1e-4, 0.95):
                r = {"kind": "hold", "thr": thr, "on": float(on), "off": 0.6 * float(on)}  # fmt: skip
                s = hold_score(p, held[:, i], r, runs)["f1"]
                if s > top + 1e-9:
                    best, top = r, s
            policy[name] = best
            continue
        x = presses[:, i]
        n, base = int((x > 0).sum()), float((x > 0).mean())
        thr = best_threshold(p, x > 0, default=max(0.05, 3 * base))
        best = {"kind": "tap", "thr": thr, "on": max(0.02, 2 * base), "gain": 1.0}
        if (
            n
        ):  # few presses to tune with: at least press about as often as the player did
            best["gain"] = float(np.clip((n + 1) / (p[p >= best["on"]].sum() + 1), 0.2, 3.0))  # fmt: skip
        if n >= 5:
            top = -1.0
            for floor in sorted({max(1e-3, m * base) for m in (0.5, 1, 2, 4, 8)} | {thr, 0.5 * thr}):  # fmt: skip
                if floor >= 0.95:
                    continue
                inside = p[p >= floor].sum()
                gain = float(np.clip((n + 1) / (inside + 1), 0.1, 3.0))
                r = {"kind": "tap", "thr": thr, "on": float(floor), "gain": gain}
                s = tap_score(p, x, r, runs)["f1"]
                if s > top + 1e-9:
                    best, top = r, s
        policy[name] = best
    for r in policy.values():
        for k in ("thr", "on", "off", "gain"):
            if r is not None and k in r:
                r[k] = round(float(r[k]), 5)
    return policy


def report(names: Sequence[str], probs: np.ndarray, held: np.ndarray, presses: np.ndarray,
           policy: Dict[str, Optional[Dict[str, Any]]], runs: Sequence[Run]) -> Dict[str, Dict[str, Any]]:  # fmt: skip
    """What the AI would have pressed on these pictures next to what the player pressed, key by key."""
    out = {}
    for i, name in enumerate(names):
        r = policy.get(name)
        if r is None:
            continue
        p = probs[:, i].astype(np.float64)
        s = hold_score(p, held[:, i], r, runs) if r["kind"] == "hold" else tap_score(p, presses[:, i], r, runs)  # fmt: skip
        out[name] = {"kind": r["kind"], **s}
    return out


# --------------------------------------------------------------------------- turning the camera with the mouse

#: mouse movement in one tenth of a second, in counts: fine steps near zero, coarse ones for fast turns
LOOK_CENTERS = [-600, -250, -110, -50, -22, -9, 0, 9, 22, 50, 110, 250, 600]
LOOK_EDGES = [-387, -166, -74, -33, -14, -4, 4, 14, 33, 74, 166, 387]
STILL = LOOK_CENTERS.index(0)


def look_bins(counts: np.ndarray) -> np.ndarray:
    """Movement in counts -> bin number."""
    return np.searchsorted(np.array(LOOK_EDGES, float), np.asarray(counts, float), side="right").astype(np.int64)  # fmt: skip


def look_move(p: np.ndarray, rule: Dict[str, float]) -> np.ndarray:
    """Bin chances (N, bins) -> movement in counts: a turn to the likelier side when it is likely enough, else still."""
    c = np.array(LOOK_CENTERS, float)
    left, right = p[:, :STILL], p[:, STILL + 1 :]
    pl, pr = left.sum(1), right.sum(1)
    to_left = pl > pr
    mean_l = (left * c[:STILL]).sum(1) / np.maximum(pl, 1e-9)
    mean_r = (right * c[STILL + 1 :]).sum(1) / np.maximum(pr, 1e-9)
    v = np.where(to_left, mean_l, mean_r) * (np.maximum(pl, pr) >= rule["on"])
    return v * rule.get("gain", 1.0)


def fit_look(p: np.ndarray, counts: np.ndarray) -> Dict[str, float]:
    """When to turn and how far, tuned on the validation pictures: right side as often as possible, same total turn."""
    true = np.sign(np.where(np.abs(counts) < LOOK_EDGES[STILL], 0, counts))
    turned = np.abs(counts[true != 0]).sum()
    if (true != 0).sum() < 5:
        return {"on": 0.6, "gain": 1.0}
    best, top = {"on": 0.5, "gain": 1.0}, -1.0
    for on in (0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.7):
        v = look_move(p, {"on": on})
        got = np.sign(v)
        s = f1(((got == true) & (true != 0)).sum(), (true != 0).sum(), (got != 0).sum())  # fmt: skip
        if s > top + 1e-9:
            gain = float(np.clip(turned / max(np.abs(v).sum(), 1e-9), 0.4, 2.0))
            best, top = {"on": on, "gain": round(gain, 3)}, s
    return best


def look_report(p: np.ndarray, counts: np.ndarray, rule: Dict[str, float]) -> Dict[str, float]:  # fmt: skip
    true = np.sign(np.where(np.abs(counts) < LOOK_EDGES[STILL], 0, counts))
    got = np.sign(look_move(p, rule))
    turns, side = true != 0, float(np.sign(true.sum()) or 1.0)
    return {
        "turning": int(turns.sum()),
        "right_side": round(float((got[turns] == true[turns]).mean()) if turns.any() else 0.0, 4),
        "f1": round(f1(((got == true) & turns).sum(), turns.sum(), (got != 0).sum()), 4),
        "always_one_side_f1": round(f1((true == side).sum(), turns.sum(), len(true)), 4),
    }  # fmt: skip
