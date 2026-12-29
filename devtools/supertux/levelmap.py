"""Read a SuperTux level file into a tile grid: which 32x32 cells are solid, can be stood on from above, or hurt.

Tile attributes come from the game's own images/tiles.strf (flags as in SuperTux src/supertux/tile.hpp:
SOLID 1, UNISOLID 2, SLOPE 16, HURTS 1024, FIRE 2048, WATER 512). Static solid objects (blocks) are added;
moving platforms and enemies are listed with their start place only.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

DATA = Path("/usr/share/games/supertux2")
SOLID, UNISOLID, SLOPE, WATER, HURTS, FIRE = 1, 2, 16, 512, 1024, 2048
BLOCKS = ("bonusblock", "infoblock", "weak", "unstable", "invisible", "brick")
ENEMIES = ("snowball", "mriceblock", "mrbomb", "jumpy", "smartball", "spiky", "sspiky", "bouncingsnowball",
           "flyingsnowball", "captainsnowball", "snowman", "haywire", "stalactite", "icecrusher", "crystallo",
           "poisonivy", "walkingleaf", "mrtree", "stumpy", "zeekling", "skullyhop", "owl", "fish", "kugelblitz",
           "toad", "mole", "goldbomb", "short_fuse", "igel", "totem", "willowisp", "ghosttree", "dart_trap", "flame",
           "ghoul", "smartblock", "angrystone", "plant", "dispenser", "yeti", "spidermite", "mrcandle", "livefire")  # fmt: skip


def tokens(text: str):
    for m in re.finditer(r';[^\n]*|\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+', text):
        if not m.group(0).startswith(";"):
            yield m.group(0)


def parse(text: str):
    stack, cur = [], []
    for t in tokens(text):
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(t)
    return cur


def field(node, key):
    for x in node:
        if isinstance(x, list) and x and x[0] == key:
            return x[1:]
    return None


@lru_cache(maxsize=None)
def tile_attrs() -> dict[int, int]:
    root = parse((DATA / "images/tiles.strf").read_text(encoding="utf-8"))[0]
    attrs: dict[int, int] = {}
    for node in root[1:]:
        if not isinstance(node, list) or not node:
            continue
        if node[0] == "tiles":
            ids, at = field(node, "ids") or [], field(node, "attributes") or []
            for i, a in zip(ids, at):
                if int(i):
                    attrs[int(i)] = int(a)
        elif node[0] == "tile":
            i, a = field(node, "id"), field(node, "attributes")
            if i:
                attrs[int(i[0])] = int(a[0]) if a else 0
    return attrs


class SectorMap:
    def __init__(self, sector: list):
        self.name = (field(sector, "name") or ["main"])[0].strip('"')
        self.w = self.h = 0
        self.cells: dict[tuple[int, int], int] = {}
        self.enemies: list[tuple[str, float, float]] = []
        self.platforms: list[tuple[float, float]] = []
        A = tile_attrs()
        for node in sector:
            if not isinstance(node, list) or not node:
                continue
            kind = node[0]
            if kind == "tilemap":
                if (
                    (field(node, "solid") or ["#f"])[0] not in ("#t", "true")
                    or field(node, "path-ref")
                    or field(node, "path")
                ):
                    continue
                w, h = int(field(node, "width")[0]), int(field(node, "height")[0])
                self.w, self.h = max(self.w, w), max(self.h, h)
                for k, t in enumerate(field(node, "tiles") or []):
                    a = A.get(int(t), 0)
                    if a & (SOLID | UNISOLID | HURTS | FIRE | WATER):
                        self.cells[(k % w, k // w)] = (
                            self.cells.get((k % w, k // w), 0) | a
                        )
            elif kind in BLOCKS or kind in ENEMIES or kind == "platform":
                x, y = field(node, "x"), field(node, "y")
                if not x or not y:
                    continue
                x, y = float(x[0]), float(y[0])
                if kind in BLOCKS:
                    self.cells[(int(x // 32), int(y // 32))] = (
                        self.cells.get((int(x // 32), int(y // 32)), 0) | SOLID
                    )
                elif kind == "platform":
                    self.platforms.append((x, y))
                else:
                    self.enemies.append((kind, x, y))

    def solid(self, c: int, r: int) -> bool:
        if c < 0 or r < 0:
            return True
        return (
            bool(self.cells.get((c, r), 0) & SOLID)
            and not self.cells.get((c, r), 0) & SLOPE
        )

    def stand(self, c: int, r: int) -> bool:
        """Can Tux stand on top of this cell?"""
        a = self.cells.get((c, r), 0)
        return bool(a & (SOLID | UNISOLID)) and not a & (HURTS | FIRE)

    def bad(self, c: int, r: int) -> bool:
        return bool(self.cells.get((c, r), 0) & (HURTS | FIRE | WATER))


def load(level: Path) -> dict[str, SectorMap]:
    root = parse(level.read_text(encoding="utf-8"))[0]
    return {
        m.name: m
        for m in (
            SectorMap(n)
            for n in root[1:]
            if isinstance(n, list) and n and n[0] == "sector"
        )
    }
