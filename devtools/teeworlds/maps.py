"""Endless practice arenas. Eight fixed maps were learned by heart (17 of 48 matches won there, 0 of 48 on new maps).

    python -m devtools.teeworlds.maps [how many]     makes .dev-data/teeworlds/made/<n>.map

Half are pieces of the eight PRACTICE maps, mirrored and joined; half are invented. The check and final maps are never
read here. Only the layer the game plays on is replaced in a copy of a practice map's file.
"""

import struct
import sys
import zlib

import numpy as np

from devtools.teeworlds.build import MAPS
from devtools.teeworlds.duel import PRACTICE

MADE = MAPS.parent / "made"
SOLID, DEATH, NOHOOK = 1, 2, 3
E = 191  # the game's first number for things on the map
SPAWN, ARMOR, HEALTH, SHOTGUN, GRENADE, NINJA, LASER = E + 1, E + 6, E + 7, E + 8, E + 9, E + 10, E + 11
THINGS = [HEALTH] * 5 + [ARMOR] * 5 + [SHOTGUN] * 2 + [GRENADE] * 2 + [LASER]


def read(path):
    """-> (head, types, item offsets, items as bytes, unpacked data blocks)"""
    b = path.read_bytes()
    _, ver, _, _, n_types, n_items, n_data, size_items, _ = struct.unpack_from("<4s8i", b)
    assert ver == 4, ver
    at = 36
    types = b[at : at + 12 * n_types]
    at += 12 * n_types
    item_at = struct.unpack_from(f"<{n_items}i", b, at)
    at += 4 * n_items
    data_at = list(struct.unpack_from(f"<{n_data}i", b, at))
    at += 8 * n_data
    items = bytearray(b[at : at + size_items])
    at += size_items
    data = [zlib.decompress(b[at + s : at + e]) for s, e in zip(data_at, data_at[1:] + [len(b) - at])]
    return types, item_at, items, data


def game_layer(item_at, items):
    """-> place of the game layer's item: type, size, version, kind, flags, version, width, height, which, ..., data"""
    for a in item_at:
        key, size = struct.unpack_from("<2i", items, a)
        if key >> 16 & 0xFFFF == 5 and size >= 60:
            v = struct.unpack_from(f"<{size // 4}i", items, a + 8)
            if v[1] == 2 and v[6] & 1:  # a tile layer, the one for the game
                return a + 8, v
    raise ValueError("no game layer")


def tiles(name):
    _, at, items, data = read(MAPS / f"{name}.map")
    _, v = game_layer(at, items)
    w, h, raw = v[4], v[5], np.frombuffer(data[v[14]], "u1").reshape(-1, 4)
    if len(raw) < w * h:  # packed: each tile says how often it repeats
        raw = np.repeat(raw, raw[:, 2].astype(int) + 1, axis=0)
    return raw[: w * h, 0].reshape(h, w).copy()


def write(grid, path):
    types, at, items, data = read(MAPS / "dm2.map")
    place, v = game_layer(at, items)
    h, w = grid.shape
    struct.pack_into("<2i", items, place + 16, w, h)
    full = np.zeros((h * w, 4), "u1")
    full[:, 0] = grid.ravel()
    data[v[14]] = full.tobytes()
    used = {v[14]}
    packed = [zlib.compress(d if i in used else d, 1) for i, d in enumerate(data)]
    starts = np.cumsum([0] + [len(p) for p in packed])[:-1]
    head_size = 36 + len(types) + 4 * len(at) + 8 * len(data)
    swap = head_size + len(items)
    size = swap + sum(map(len, packed))
    out = struct.pack("<4s8i", b"DATA", 4, size - 16, swap - 16, len(types) // 12, len(at), len(data), len(items), sum(map(len, packed)))
    out += types + struct.pack(f"<{len(at)}i", *at) + struct.pack(f"<{len(data)}i", *starts) + struct.pack(f"<{len(data)}i", *map(len, data))
    path.write_bytes(out + bytes(items) + b"".join(packed))


def piece(rng):
    """Two parts of practice maps, each perhaps mirrored, next to each other."""
    h = int(rng.integers(24, 44))
    out = []
    for _ in range(int(rng.integers(1, 3))):
        g = tiles(PRACTICE[rng.integers(8)])
        w = min(g.shape[1] - 2, int(rng.integers(26, 52)))
        y, x = rng.integers(max(1, g.shape[0] - h)), rng.integers(max(1, g.shape[1] - w))
        g = g[y : y + h, x : x + w]
        g = np.pad(g, ((h - g.shape[0], 0), (0, 0)), constant_values=SOLID)
        out.append(g[:, ::-1] if rng.random() < 0.5 else g)
    return np.hstack(out)


def invent(rng):
    """Rooms and halls: solid blocks, thin platforms, steps, sometimes a pit."""
    h, w = int(rng.integers(22, 48)), int(rng.integers(36, 90))
    g = np.zeros((h, w), "u1")
    floor = h - int(rng.integers(3, 7))
    y = floor
    for x in range(w):  # an uneven ground
        if rng.random() < 0.15:
            y = int(np.clip(y + rng.integers(-3, 4), h // 2, h - 3))
        g[y:, x] = SOLID
    for _ in range(int(h * w / rng.integers(70, 180))):
        a, b = rng.integers(h - 2), rng.integers(w - 4)
        tall, wide = (1 + rng.integers(2), rng.integers(4, 16)) if rng.random() < 0.6 else (rng.integers(3, 10), rng.integers(1, 7))
        g[a : a + tall, b : b + wide] = NOHOOK if rng.random() < 0.15 else SOLID
    for _ in range(rng.integers(3)):  # a hall through everything
        a = rng.integers(3, h - 8)
        g[a : a + rng.integers(3, 6), 2:-2] = 0
    if rng.random() < 0.3:
        b = rng.integers(3, w - 12)
        g[h // 2 :, b : b + rng.integers(4, 9)] = 0
        g[-3:, b : b + 9] = DEATH
    return g


def finish(g, rng):
    """A closed arena in one piece, with places to start and things to pick up. None when it is too small."""
    g = np.where(g < 4, g, 0).astype("u1")
    g[[0, -1]] = g[:, [0, -1]] = SOLID
    free = (g == 0) & (np.roll(g, 1, 0) != SOLID)  # a player is nearly two tiles high
    seen, best = np.zeros_like(g, bool), []
    for start in zip(*np.nonzero(free)):
        if seen[start]:
            continue
        todo, part = [start], []
        seen[start] = True
        while todo:
            y, x = todo.pop()
            part.append((y, x))
            for n in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if g[n] == 0 and not seen[n]:
                    seen[n] = True
                    todo.append(n)
        if len(part) > len(best):
            best = part
    keep = np.zeros_like(seen)
    keep[tuple(np.array(best).T)] = True
    g[(g == 0) & ~keep] = SOLID
    under = np.roll(g, -1, 0)
    stand = np.argwhere(keep & free & np.isin(under, (SOLID, NOHOOK)))
    if len(best) < 350 or len(stand) < 30:
        return None
    rng.shuffle(stand)
    for k, (y, x) in enumerate(stand[: int(rng.integers(4, 9))]):
        g[y, x] = SPAWN
    for (y, x), t in zip(stand[9:], rng.permutation(THINGS)[: int(rng.integers(8, 16))]):
        g[y, x] = t
    return g


def make(seed, path):
    rng = np.random.default_rng(seed)
    while True:
        g = finish((piece if rng.random() < 0.5 else invent)(rng), rng)
        if g is not None:
            write(g, path)
            return g


if __name__ == "__main__":
    MADE.mkdir(exist_ok=True)
    for k in range(int(sys.argv[1]) if len(sys.argv) > 1 else 600):
        make(50_000 + k, MADE / f"{k}.map")
