"""Public ball coordinates, six shot options and the local FooBillard++ bridge."""

from __future__ import annotations

import math
import os
import random
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Tuple

from .adapter import AdapterError

HALF_WIDTH, HALF_LENGTH = 0.5334, 1.0668
DIAMETER = 0.05715
POWER = 0.31
POCKETS = tuple(
    complex(HALF_WIDTH * x, HALF_LENGTH * y)
    for x, y in ((1, 0), (-1, 0), (1, 1), (-1, 1), (-1, -1), (1, -1))
)
ACTIONS = ("side-a", "side-b", "far-a", "far-b", "near-b", "near-a")
FEATURES = (
    "alignment",
    "cut",
    "travel",
    "cue_travel",
    "side",
    "entry",
    "cut_travel",
    "cue_rail_gap",
    "nine_rail_gap",
)
Table = Tuple[complex, complex]


def layout(split: str, seed: int) -> Table:
    """Independent random streams. Play always uses the practice namespace."""
    rng = random.Random(f"foobillard/{split}/{seed}")
    while True:
        cue, nine = (
            complex(rng.uniform(-0.42, 0.42), rng.uniform(-0.94, 0.94))
            for _ in range(2)
        )
        if abs(cue - nine) >= 0.2:
            return cue, nine


def _vectors(table: Table, pocket: complex) -> Tuple[complex, complex]:
    cue, nine = table
    path = pocket - nine
    # The cue center needs to reach a point one ball diameter behind the nine.
    return nine - DIAMETER * path / abs(path) - cue, path


def features(table: Table) -> list:
    """The same geometry for each candidate. No engine predictions or teacher labels."""
    rows = []
    for pocket in POCKETS:
        approach, path = _vectors(table, pocket)
        direction = path / abs(path)
        relative = approach / abs(approach) / direction
        cut = abs(relative.imag)
        entry = (direction / (pocket / abs(pocket))).real
        gaps = [min(HALF_WIDTH - abs(p.real), HALF_LENGTH - abs(p.imag)) for p in table]
        rows.append(
            [
                relative.real,
                cut,
                abs(path),
                abs(approach),
                float(pocket.imag == 0),
                entry,
                cut * abs(path),
                *gaps,
            ]
        )
    return rows


def engine_path() -> Path:
    # Only the local process owner configures the executable. Never read a
    # command or a path from the model, an HTTP request or the game directory.
    path = Path(os.environ.get("BOTMMO_FOOBILLARD_ENGINE", ""))
    if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
        raise AdapterError(
            "Set BOTMMO_FOOBILLARD_ENGINE to the absolute path of the local shot helper"
        )
    return path


@dataclass(frozen=True)
class Result:
    potted: bool
    scratch: bool
    contact: bool
    pocket: int
    frames: Tuple[Table, ...]

    @property
    def won(self) -> bool:
        return self.potted and self.contact and not self.scratch


def _parse(line: str, trace: bool) -> Result:
    values = [float(s) for s in line.split()]
    size = len(values)
    if (
        size < (12 if trace else 8)
        or size > (3008 if trace else 8)
        or size % 4
        or not all(math.isfinite(x) for x in values)
        or not all(x in (0, 1) for x in values[:3])
        or values[7] not in (range(6) if values[0] else (-1,))
    ):
        raise ValueError("Malformed shot result")
    samples = [
        tuple(complex(values[j], values[j + 1]) for j in (i, i + 2))
        for i in range(8, size, 4)
    ]
    if trace:
        samples.append((complex(*values[3:5]), complex(*values[5:7])))
    return Result(
        bool(values[0]),
        bool(values[1]),
        bool(values[2]),
        int(values[7]),
        tuple(samples),
    )


def shoot(shots: Iterable[Tuple[Table, int]], *, trace: bool = False) -> List[Result]:
    """Score only the chosen strokes. A process fault invalidates the batch."""
    lines = []
    for table, action in shots:
        if action not in range(len(POCKETS)):
            raise ValueError("Invalid pocket")
        aim, _ = _vectors(table, POCKETS[action])
        cue, nine = table
        angle = math.atan2(aim.imag, aim.real)
        lines.append(f"{cue.real} {cue.imag} {nine.real} {nine.imag} {angle} {POWER}\n")
    if not lines or (trace and len(lines) != 1):
        raise ValueError("Expected shots, or a single traced shot")
    try:
        process = subprocess.run(
            [str(engine_path())] + (["--trace"] if trace else []),
            input="".join(lines),
            capture_output=True,
            text=True,
            timeout=2 if trace else 10 + len(lines) * 0.1,
            check=True,
        )
        output = process.stdout.splitlines()
        if len(output) != len(lines):
            raise ValueError("Wrong result count")
        return [_parse(line, trace) for line in output]
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise AdapterError("FooBillard++ could not score every shot") from exc
