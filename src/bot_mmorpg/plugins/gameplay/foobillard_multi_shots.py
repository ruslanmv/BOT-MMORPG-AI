"""Geometry and the offline five-ball protocol. No outcome enters the decisions."""

from __future__ import annotations

import math
import os
import random
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Tuple

from .adapter import AdapterError
from .foobillard_shots import DIAMETER, HALF_LENGTH, HALF_WIDTH, POCKETS

BALLS = (0, 1, 2, 4, 8)
POWERS = (0.18, 0.26, 0.38)
_OPTIONS = tuple(
    (target, pocket, power)
    for target in (1, 2)
    for pocket in range(len(POCKETS))
    for power in POWERS
)
ACTIONS = tuple(f"ball{t}-pocket{p}-{round(v * 100)}" for t, p, v in _OPTIONS)
FEATURES = (
    "alignment",
    "cut",
    "travel",
    "cue_travel",
    "side",
    "entry",
    "cut_travel",
    "cue_clearance",
    "target_clearance",
    "cue_blocked",
    "target_blocked",
    "speed",
    "energy_margin",
    "shortfall",
    "deflection",
    "target_rail",
    "cue_rail",
)
Table = Tuple[complex, ...]


def decode(action):
    if type(action) is not int or action not in range(len(_OPTIONS)):
        raise ValueError("Invalid five-ball shot")
    return _OPTIONS[action]


def _vectors(table, target, pocket):
    path = POCKETS[pocket] - table[target]
    aim = table[target] - DIAMETER * path / abs(path) - table[0]
    return aim, path


def _alignment(table, target, pocket):
    aim, path = _vectors(table, target, pocket)
    return (aim / abs(aim) / (path / abs(path))).real


def _space(p, others):
    return (
        abs(p.real) <= 0.42
        and abs(p.imag) <= 0.94
        and all(abs(p - q) >= 0.12 for q in others)
    )


def layout(split: str, seed: int) -> Table:
    """Odd tables block the best straight shot without inspecting its outcome."""
    rng = random.Random(f"foobillard_multi/{split}/{seed}")

    def draw(others):
        while True:
            p = complex(rng.uniform(-0.42, 0.42), rng.uniform(-0.94, 0.94))
            if _space(p, others):
                return p

    while True:
        balls = []
        for _ in range(3):
            balls.append(draw(balls))
        if seed % 2:
            target, pocket, _ = max(_OPTIONS, key=lambda a: _alignment(balls, *a[:2]))
            aim, path = _vectors(balls, target, pocket)
            segments = [(balls[0], aim), (balls[target], path)]
            rng.shuffle(segments)
            candidates = [p + v * f for p, v in segments for f in (0.5, 0.35, 0.65)]
            blocker = next((x for x in candidates if _space(x, balls)), None)
            if blocker is None:
                continue
            pair = [blocker, draw([*balls, blocker])]
            balls.extend(pair if seed % 4 == 1 else reversed(pair))
        else:
            balls.append(draw(balls))
            balls.append(draw(balls))
        return tuple(balls)


def _clearance(start, vector, others):
    def distance(point):
        rel = (point - start) / vector
        nearest = min(1, max(0, rel.real))
        return abs(rel - nearest) * abs(vector)

    return min(1.0, min(map(distance, others)) / DIAMETER - 1)


def _rail(p):
    return min(HALF_WIDTH - abs(p.real), HALF_LENGTH - abs(p.imag))


def features(table: Table) -> list:
    """Measure obstruction on both segments and approximate rolling reach."""
    rows = []
    for target, pocket, _ in _OPTIONS[:: len(POWERS)]:
        aim, path = _vectors(table, target, pocket)
        others = [p for i, p in enumerate(table) if i not in (0, target)]
        cue_gap = _clearance(table[0], aim, others)
        target_gap = _clearance(table[target], path, others)
        direction = path / abs(path)
        relative = aim / abs(aim) / direction
        alignment, cut = relative.real, abs(relative.imag)
        hole = POCKETS[pocket]
        entry = (direction / (hole / abs(hole))).real
        for power in POWERS:
            # Approximate slide-to-roll loss and the normal component transferred
            # on impact. The network can correct this proxy with engine examples.
            rolling = (7 * power * 5 / 7) ** 2
            delivered = max(0, rolling - 0.2943 * abs(aim)) * max(0, alignment) ** 2
            margin = 0.51 * delivered - 0.2943 * abs(path)
            rows.append(
                [
                    alignment,
                    cut,
                    abs(path),
                    abs(aim),
                    float(pocket < 2),
                    entry,
                    cut * abs(path),
                    cue_gap,
                    target_gap,
                    float(cue_gap < 0),
                    float(target_gap < 0),
                    power * 3,
                    margin,
                    max(0, -margin),
                    power * cut * 3,
                    _rail(table[target]),
                    _rail(table[0]),
                ]
            )
    return rows


def engine_path() -> Path:
    path = Path(os.environ.get("BOTMMO_FOOBILLARD_MULTI_ENGINE", ""))
    if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
        raise AdapterError(
            "Set BOTMMO_FOOBILLARD_MULTI_ENGINE to the local five-ball helper"
        )
    return path


@dataclass(frozen=True)
class Result:
    first: int
    pockets: Tuple[int, ...]
    frames: Tuple[Table, ...]
    action: int

    @property
    def scratch(self):
        return self.pockets[0] != -1

    @property
    def won(self):
        target, pocket, _ = decode(self.action)
        return (
            self.first == target
            and self.pockets[target] == pocket
            and not self.scratch
            and self.pockets[3:] == (-1, -1)
            and -2 not in self.pockets
        )


def _parse(line, action, trace):
    tokens = line.split()
    if (
        len(tokens) < (26 if trace else 16)
        or len(tokens) > (7516 if trace else 16)
        or (len(tokens) - 16) % 10
    ):
        raise ValueError("Malformed five-ball result")
    first, *pockets = map(int, tokens[:6])
    values = list(map(float, tokens[6:]))
    if (
        first not in (-1, 1, 2, 4, 8)
        or any(p not in range(-2, 6) for p in pockets)
        or not all(math.isfinite(x) for x in values)
    ):
        raise ValueError("Invalid physics outcome")
    frames = []
    if trace:
        for i in [*range(10, len(values), 10), 0]:
            frames.append(
                tuple(complex(values[j], values[j + 1]) for j in range(i, i + 10, 2))
            )
    return Result(first, tuple(pockets), tuple(frames), action)


def shoot(shots: Iterable[Tuple[Table, int]], *, trace=False):
    """Simulate the supplied options only. An invalid result aborts the whole batch."""
    lines = []
    actions = []
    for table, action in shots:
        target, pocket, power = decode(action)
        aim, _ = _vectors(table, target, pocket)
        coords = " ".join(f"{z.real} {z.imag}" for z in table)
        lines.append(f"{coords} {math.atan2(aim.imag, aim.real)} {power}\n")
        actions.append(action)
    if not lines or (trace and len(lines) != 1):
        raise ValueError("Supply shots or a single traced shot")
    try:
        proc = subprocess.run(
            [str(engine_path())] + (["--trace"] if trace else []),
            input="".join(lines),
            text=True,
            capture_output=True,
            check=True,
            timeout=3 if trace else 10 + 0.12 * len(lines),
        )
        output = proc.stdout.splitlines()
        if len(output) != len(actions):
            raise ValueError("Wrong result count")
        return [_parse(line, act, trace) for line, act in zip(output, actions)]
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise AdapterError("Five-ball engine failed to score all shots") from exc
