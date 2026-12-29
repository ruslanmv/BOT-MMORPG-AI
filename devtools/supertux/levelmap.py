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
        self.platforms: list[
            dict
        ] = []  # {"nodes": [(x, y, secs)], "mode", "running", "w"}
        paths = {}
        for node in sector:
            if (
                isinstance(node, list)
                and node
                and node[0] == "path"
                and field(node, "name")
            ):
                inner = field(node, "path")
                if inner:
                    paths[field(node, "name")[0].strip('"')] = inner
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
            elif kind == "platform":
                ref = field(node, "path-ref")
                inner = paths.get(ref[0].strip('"')) if ref else field(node, "path")
                if not inner:
                    continue
                nodes = []
                for n in inner:
                    if isinstance(n, list) and n and n[0] == "node":
                        t = field(n, "time")
                        nodes.append(
                            (
                                float(field(n, "x")[0]),
                                float(field(n, "y")[0]),
                                float(t[0]) if t else 1.0,
                            )
                        )
                mode = [
                    m for m in inner if isinstance(m, list) and m and m[0] == "mode"
                ]
                sprite = (field(node, "sprite") or [""])[0]
                w = 160 if "five" in sprite else 64 if "small" in sprite else 96
                if nodes:
                    self.platforms.append({"nodes": nodes, "mode": mode[0][1].strip('"') if mode else "circular",
                                           "running": (field(node, "running") or ["#t"])[0] != "#f", "w": w})  # fmt: skip
            elif kind in BLOCKS or kind in ENEMIES:
                x, y = field(node, "x"), field(node, "y")
                if not x or not y:
                    continue
                x, y = float(x[0]), float(y[0])
                if kind in BLOCKS:
                    self.cells[(int(x // 32), int(y // 32))] = (
                        self.cells.get((int(x // 32), int(y // 32)), 0) | SOLID
                    )
                else:
                    self.enemies.append((kind, x, y))

    def platform_pos(self, p: dict, t: float) -> tuple[float, float]:
        """Where a platform is t seconds after the sector started (its path from the level file)."""
        nodes = p["nodes"]
        if not p["running"] or len(nodes) < 2:
            return nodes[0][:2]
        legs = list(zip(nodes, nodes[1:]))
        if p["mode"] == "circular":
            legs.append((nodes[-1], nodes[0]))
        elif p["mode"] == "pingpong":
            legs += [(b, a) for a, b in reversed(list(zip(nodes, nodes[1:])))]
        total = sum(a[2] for a, _b in legs) or 1.0
        if p["mode"] == "oneshot" and t >= total:
            return nodes[-1][:2]
        t %= total
        for a, b in legs:
            if t <= a[2]:
                f = t / a[2] if a[2] else 1.0
                return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
            t -= a[2]
        return nodes[-1][:2]

    def platform_cells(self, t: float) -> set[tuple[int, int]]:
        out = set()
        for p in self.platforms:
            x, y = self.platform_pos(p, t)
            for c in range(int(x // 32), int((x + p["w"] - 1) // 32) + 1):
                out.add((c, int(y // 32)))
        return out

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
