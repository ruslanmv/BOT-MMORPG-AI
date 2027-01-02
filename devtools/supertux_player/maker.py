"""Makes thousands of new SuperTux levels, because 84 are far too few to learn from.

Each new level is a row of pieces. Most pieces come from the practice levels (never from check,
final or Halloween levels); some are made up here: pits, steps, spikes, snowballs.

    python -m devtools.supertux_player.maker 3000
"""

import re
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np

from .build import DATA, ROOT
from .levels import levels

MADE = ROOT / "made"
HIGH, FLOOR, STONE, SPIKES = 40, 24, 11, 295
FOES = (
    "mrbomb stalactite snowball jumpy mriceblock walkingleaf smartball spiky poisonivy "
    "bouncingsnowball flyingsnowball flame short_fuse captainsnowball snail crystallo iceflame "
    "igel skullyhop zeekling ghoul spidermite livefire haywire willowisp"
).split()
THINGS = [*FOES, "bonusblock", "brick", "unstable_tile", "weak_block", "trampoline", "powerup"]


def parse(text):
    """Nested lists from the game's ( ) files."""
    words = re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()]+', re.sub(r"(?m)^\s*;.*$", "", text))
    stack = [[]]
    for w in words:
        if w == "(":
            stack.append([])
        elif w == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(w)
    return stack[0][0]


def text(x):
    return "(" + " ".join(map(text, x)) + ")" if isinstance(x, list) else x


def get(x, key):
    return next((p for p in x[1:] if isinstance(p, list) and p and p[0] == key), None)


@lru_cache(None)
def kinds():
    """What each picture tile does: 1 solid, 2 only from above, 1024 hurts ..."""
    found = np.zeros(10000, np.int64)
    bits = dict(solid=1, unisolid=3, ice=256, water=512, hurts=1024, fire=2048)
    for part in parse((DATA / "images/tiles.strf").read_text())[1:]:
        if part[0] == "tile":
            value = sum(
                v for k, v in bits.items() if (p := get(part, k)) and p[1] == "#t" and k != "unisolid"
            )
            if (p := get(part, "unisolid")) and p[1] == "#t":
                value |= 3
            if get(part, "slope-type"):
                value |= 17
            found[int(get(part, "id")[1])] = value
        elif part[0] == "tiles" and get(part, "attributes"):
            for i, a in zip(get(part, "ids")[1:], get(part, "attributes")[1:]):
                found[int(i)] = int(a)
    return found


@lru_cache(None)
def source(name):
    """The solid tiles and the things of one practice level."""
    level = parse((DATA / "levels" / f"{name}.stl").read_text(errors="replace"))
    room = next(p for p in level if isinstance(p, list) and p[0] == "sector")
    grid, things = None, []
    for p in room[1:]:
        if p[0] == "tilemap" and (s := get(p, "solid")) and s[1] == "#t" and not get(p, "path"):
            w, h = int(get(p, "width")[1]), int(get(p, "height")[1])
            tiles = np.array(get(p, "tiles")[1:], np.int64).reshape(h, w)
            if grid is None:
                grid = tiles
            elif grid.shape == tiles.shape:
                grid = np.where(grid == 0, tiles, grid)
        elif p[0] in THINGS and get(p, "x") and get(p, "y"):
            keep = [q for q in p if not isinstance(q, list) or "script" not in q[0] and q[0] != "path"]
            things.append(keep)
    return grid, things


def floors(grid):
    """For each column: the row of a floor Tux can stand on, or -1."""
    k = kinds()[np.clip(grid, 0, 9999)]
    solid, bad = (k & 1) > 0, (k & (1024 | 2048 | 512)) > 0
    out = np.full(grid.shape[1], -1)
    for c in range(grid.shape[1]):
        for r in range(grid.shape[0] - 1, 4, -1):
            if solid[r, c] and not bad[r, c] and not (k[r, c] & 16) and not solid[r - 4 : r, c].any() and not bad[r - 4 : r, c].any():
                out[c] = r
                break
    return out


@lru_cache(None)
def ready(name):
    grid, things = source(name)
    return (grid, things, floors(grid)) if grid is not None else None


def borrowed(rng):
    """A piece of a practice level that starts and ends on a floor."""
    names = levels("practice")
    for _ in range(40):
        got = ready(names[rng.integers(len(names))])
        if not got or got[0].shape[1] < 90:
            continue
        grid, things, floor = got
        a = int(rng.integers(8, grid.shape[1] - 60))
        b = a + int(rng.integers(18, 46))
        while b < grid.shape[1] - 10 and floor[b] < 0:
            b += 1
        if floor[a] < 0 or floor[b] < 0:
            continue
        part = []
        for p in things:
            x, y = float(get(p, "x")[1]), float(get(p, "y")[1])
            if (a + 3) * 32 < x < b * 32:
                part.append((p, x - a * 32, y))
        return grid[:, a : b + 1], part, int(floor[a]), int(floor[b])
    return invented(rng)


def invented(rng):
    """A made-up piece: steps, pits, spikes, snowballs."""
    wide = int(rng.integers(16, 34))
    grid, part, level = np.zeros((HIGH, wide), np.int64), [], FLOOR
    c = 0
    while c < wide:
        n, kind = int(rng.integers(3, 8)), rng.random()
        if 2 < c < wide - n - 3 and kind < 0.3:
            n = int(rng.integers(2, 6))  # a pit, sometimes with spikes
            if rng.random() < 0.4:
                grid[level + 2 :, c : c + n] = STONE
                grid[level + 1, c : c + n] = SPIKES
        else:
            if c and rng.random() < 0.6:
                level = int(np.clip(level + rng.integers(-3, 4), FLOOR - 8, FLOOR + 6))
            grid[level:, c : c + n] = STONE
            if c and rng.random() < 0.45:
                foe = ["snowball", "bouncingsnowball", "mriceblock", "jumpy", "spiky", "smartball", "mrbomb"]
                foe = foe[rng.integers(len(foe))]
                part.append(([foe, ["direction", '"left"'], ["x", "0"], ["y", "0"]], (c + 1) * 32.0, (level - 1.2) * 32))
            if rng.random() < 0.25:
                grid[level - 4, c : c + n] = STONE
        c += n
    last = next(r for r in range(5, HIGH) if grid[r:, -1].all())
    first = next(r for r in range(5, HIGH) if grid[r:, 0].all())
    return grid, part, first, last


def flat(wide):
    grid = np.zeros((HIGH, wide), np.int64)
    grid[FLOOR:] = STONE
    return grid, [], FLOOR, FLOOR


def make(number):
    rng = np.random.default_rng(900000 + number)
    pieces, now, things, wide = [], FLOOR, [], 0
    count = int(rng.integers(3, 8))
    for k in range(count + 2):
        for _ in range(20):
            grid, part, first, last = (
                flat(12 if k == 0 else 20) if k in (0, count + 1)
                else borrowed(rng) if rng.random() < 0.75 else invented(rng)
            )  # fmt: skip
            move = now - first
            if 8 <= last + move <= HIGH - 4:
                break
        else:
            continue
        piece = np.zeros((HIGH, grid.shape[1]), np.int64)
        for r in range(HIGH):
            at = r - move
            if 0 <= at < len(grid):
                piece[r] = grid[at]
            elif at >= len(grid):
                piece[r] = np.where((kinds()[np.clip(grid[-1], 0, 9999)] & 1) > 0, STONE, 0)
        for p, x, y in part:
            high = y + move * 32
            if 0 < high < HIGH * 32:
                spot = [["x", f"{x + wide * 32:.0f}"] if isinstance(q, list) and q[0] == "x"
                        else ["y", f"{high:.0f}"] if isinstance(q, list) and q[0] == "y" else q for q in p]  # fmt: skip
                things.append(text(spot))
        pieces.append(piece)
        wide += piece.shape[1]
        now = last + move
    grid = np.concatenate(pieces, 1)
    rows = "\n".join(" ".join(map(str, r)) for r in grid)
    goal = (wide - 12) * 32
    lines = [
        '(supertux-level (version 3) (name "practice") (author "level maker") (license "CC-by-sa 3.0")',
        '(sector (name "main") (camera (name "Camera") (mode "normal"))',
        f'(spawnpoint (name "main") (x 96) (y {(FLOOR - 1) * 32 - 8}))',
        *things,
        f'(sequencetrigger (sequence "endsequence") (width 32) (height {HIGH * 32}) (x {goal}) (y 0))',
        f'(sequencetrigger (sequence "stoptux") (width 32) (height {HIGH * 32}) (x {goal + 256}) (y 0))',
        f'(tilemap (solid #t) (z-pos 0) (name "world") (width {wide}) (height {HIGH}) (tiles\n{rows}))))',
    ]
    (MADE / "made").mkdir(parents=True, exist_ok=True)
    (MADE / "made" / f"{number}.stl").write_text("\n".join(lines))
    return wide, len(things)


if __name__ == "__main__":
    with ProcessPoolExecutor(2) as pool:
        got = list(pool.map(make, range(int(sys.argv[1])), chunksize=50))
    print(len(got), "levels, mean width", np.mean([g[0] for g in got]), "things", np.mean([g[1] for g in got]))
