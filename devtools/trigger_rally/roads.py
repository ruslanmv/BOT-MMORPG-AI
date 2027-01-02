"""All original Trigger Rally roads for private, headless driving tests.

    python -m devtools.trigger_rally.roads fetch    # data, native driver, road list
    python -m devtools.trigger_rally.roads list

The split is fixed by map name before any driving: see docs/trigger-rally-new-roads.md.
"""

import hashlib
import heapq
import io
import json
import math
import os
import subprocess
import sys
import tarfile
import zipfile
from concurrent.futures import ProcessPoolExecutor
from xml.etree import ElementTree

import numpy as np
from PIL import Image

from .build import replace, translation_unit
from .fetch import (
    PKG,
    ROOT,
    SHA,
    download,
    require_dev,
    target,
    verify_runtime,
    verify_sources,
)

ROADS = ROOT / "roads"
RADIUS = 30
MARGIN = float(os.environ.get("RALLY_MARGIN", 5))  # metres kept to the road edge
SPENT = {"warmup"}  # the one road every earlier lesson came from


def split(folder):
    """A third of the map folders is kept for the final, a quarter of the rest for checks.

    Decided by the folder name alone, before any driving.
    """
    a, b = hashlib.sha256(folder.encode()).digest()[:2]
    return "final" if a % 3 == 0 else "check" if b % 4 == 0 else "practice"


def _pair(text, scale):
    return [float(v) * s for v, s in zip(text.split(","), scale)]


def _read(archive, name):
    """One road as plain data, or the reason why this program cannot load it."""
    try:
        level = ElementTree.fromstring(archive.read(name))
    except ElementTree.ParseError:
        return "unreadable file"
    land, race = level.find("terrain"), level.find("race")
    if race.get("laps"):
        return "several laps"
    here = name.rsplit("/", 1)[0] + "/"
    images = {}
    for key, attr in (("h", "heightmap"), ("r", "roadmap"), ("t", "terrainmap")):
        file = land.get(attr)
        if not file or here + file not in archive.namelist():
            return "no " + attr
        images[key] = Image.open(io.BytesIO(archive.read(here + file)))
    n = images["h"].width
    if {i.size for i in images.values()} != {(n, n)}:
        return "maps of different sizes"
    if images["r"].mode != "L" or images["t"].mode != "RGB":
        return "other image format"
    scale = [float(v) for v in race.get("coordscale").split(",")]
    begin = race.find("startposition")
    if begin is None or not begin.get("oridegrees"):
        return "no start direction"
    node = land.find("blurfilter")
    blur = node and [
        [float(v) for v in row.get("data").split()] for row in node.findall("row")
    ]
    flip = Image.Transpose.FLIP_TOP_BOTTOM
    raw = {
        # the game reads the first channel of the height picture
        "h": np.asarray(images["h"].transpose(flip)).reshape(n, n, -1)[:, :, 0],
        "r": np.asarray(images["r"].transpose(flip)),
        "t": np.asarray(images["t"].transpose(flip)),
    }
    return dict(
        name=level.get("name"),
        file=name,
        pixels=n,
        tile=int(land.get("tilesize", 32)),
        hz=float(land.get("horizontalscale", 1)),
        vt=float(land.get("verticalscale", 1)),
        start=_pair(begin.get("pos"), scale)[:2],
        degrees=float(begin.get("oridegrees")),
        goals=[
            _pair(c.get("coords"), scale)
            for c in race.findall("checkpoint")
            if not c.get("notes")
        ],
        # checkpoints with driving notes do not count, but they show the intended road
        guide=[
            [*_pair(c.get("coords"), scale), not c.get("notes")]
            for c in race.findall("checkpoint")
        ],
        target_s=float(race.get("targettime")),
        blur=blur or None,
    ), raw


def _compile(out):
    unit = translation_unit("drive_road.cpp")
    # a road may bring its own height filter: blur.txt in its folder
    first = "  totsizesq = totsize * totsize;"
    unit = replace(unit, first, "  own_blur(blurfilter);\n" + first)
    libs = "-Isrc/include -Iusr/include -Iusr/include/SDL2 -Iusr/include/x86_64-linux-gnu"
    subprocess.run(
        ["g++", "-std=gnu++17", "-O2", "-ffunction-sections", "-fdata-sections"]
        + libs.split()
        + ["-Wl,--gc-sections", f"-Wl,-rpath,{ROOT}", "-o", str(out), "-x", "c++", "-"]
        + ["-x", "none", "libtinyxml2.so.11"],
        cwd=ROOT,
        input=unit.encode(),
        check=True,
    )


def fetch():
    require_dev()
    verify_sources()
    verify_runtime()
    with tarfile.open(fileobj=io.BytesIO(download(PKG, SHA))) as tar:
        member = next(m for m in tar if m.name.endswith("/data/data.zip"))
        archive = zipfile.ZipFile(io.BytesIO(tar.extractfile(member).read()))
    _compile(ROOT / "drive-road")
    for name in archive.namelist():
        if name.endswith(".vehicle"):
            folder = target("cars")
            folder.mkdir(exist_ok=True)
            (folder / name.rsplit("/", 1)[1]).write_bytes(archive.read(name))
    found, left_out = {}, {}
    for name in sorted(n for n in archive.namelist() if n.endswith(".level")):
        key = name.rsplit("/", 1)[1][:-6]
        result = _read(archive, name)
        if isinstance(result, str):
            left_out[key] = result
            continue
        info, raw = result
        folder = target("roads/" + key)
        folder.mkdir(parents=True, exist_ok=True)
        for channel, data in raw.items():
            (folder / f"{channel}.raw").write_bytes(data.tobytes())
        rows = info.pop("blur") or []
        (folder / "blur.txt").write_text(
            "\n".join(" ".join(map(str, row)) for row in rows)
        )
        info["folder"] = name.rsplit("/", 2)[1]
        info["split"] = "spent" if info["folder"] in SPENT else split(info["folder"])
        found[key] = info
    (ROADS / "roads.json").write_text(json.dumps(found))
    (ROADS / "left_out.json").write_text(json.dumps(left_out, indent=1))
    return found, left_out


def load():
    return json.loads((ROADS / "roads.json").read_text())


def _edge_distance(road):
    """Cells to the nearest off-road cell, capped at 3. The map repeats at its borders."""
    depth = road.astype(np.int8)
    inner = road
    for _ in range(2):
        s = inner
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            s = s & np.roll(inner, (dy, dx), (0, 1))
        inner = s
        depth = depth + inner
    return depth


# the game's own table (terrainmap.h): colour of the ground, grip, drag
GROUND = (
    ((80, 60, 100), 1.5, 0.0),
    ((140, 80, 180), 1.2, 0.0),
    ((200, 140, 255), 0.5, 0.0),
    ((180, 220, 255), 0.2, 0.0),
    ((255, 255, 255), 0.3, 0.5),
    ((255, 220, 0), 1.0, 0.05),
    ((255, 255, 140), 0.75, 0.55),
    ((255, 200, 200), 0.9, 0.05),
    ((255, 140, 140), 0.7, 0.25),
    ((255, 0, 0), 1.1, 0.15),
    ((160, 0, 0), 0.6, 0.4),
    ((140, 140, 140), 0.9, 0.1),
    ((0, 0, 0), 0.6, 0.2),
    ((0, 180, 0), 0.4, 0.1),
    ((0, 90, 0), 0.4, 0.7),
    ((0, 0, 255), 0.2, 0.6),
)


def ground(key, n):
    """Grip and drag of every map cell. Colours outside the table count as plain road."""
    rgb = np.fromfile(ROADS / key / "t.raw", np.uint8).reshape(n, n, 3).astype(int)
    code = rgb @ np.array([65536, 256, 1])
    hold, drag = np.ones((n, n)), np.zeros((n, n))
    for (r, g, b), friction, resistance in GROUND:
        here = code == r * 65536 + g * 256 + b
        hold[here], drag[here] = friction, resistance
    return hold, drag


def edge_metres(road, hz, most=8):
    """Metres from each map cell to the edge of the road, up to `most` cells."""
    far = np.where(road, float(most), 0.0)
    for _ in range(most):
        for axis in (0, 1):
            for step in (1, -1):
                near = np.roll(far, step, axis)
                far = np.minimum(far, near + 1)
                far = np.minimum(far, np.roll(near, 1, 1 - axis) + 1.4142)
                far = np.minimum(far, np.roll(near, -1, 1 - axis) + 1.4142)
    return far * hz


def racing_line(route, room, hz, goals, margin):
    """Straighten the line as far as the road is wide: outside, inside, outside.

    Every step makes the line less bent. Near the edge of the road it is pushed back.
    """
    n = len(room)
    push_x = (np.roll(room, -1, 1) - np.roll(room, 1, 1)) / (2 * hz)
    push_y = (np.roll(room, -1, 0) - np.roll(room, 1, 0)) / (2 * hz)

    def look(field, p):
        q = p / hz
        lo = np.floor(q).astype(int)
        f = q - lo
        return sum(
            field[(lo[:, 1] + b) % n, (lo[:, 0] + a) % n]
            * np.abs(1 - a - f[:, 0])
            * np.abs(1 - b - f[:, 1])
            for a in (0, 1)
            for b in (0, 1)
        )

    p = route.copy()
    tied, first = [], 0
    for goal in goals:
        ahead = np.hypot(*(p[first:] - goal).T)
        hit = np.flatnonzero(ahead < 26)
        if len(hit):
            stop = hit[0] + np.argmax(np.r_[ahead[hit[0] :] >= 26, True])
            first += hit[0] + int(ahead[hit[0] : stop].argmin())
            tied.append((first, goal))
    at = np.array([a for a, _ in tied], int)
    spot = np.array([g for _, g in tied], float).reshape(-1, 2)
    for h, rounds in ((16, 300), (8, 400), (4, 400), (2, 300), (1, 100)):
        if len(p) <= 4 * h + 1:
            continue
        for _ in range(rounds):
            bend = p[: -4 * h] - 4 * p[h : -3 * h] + 6 * p[2 * h : -2 * h]
            bend += -4 * p[3 * h : -h] + p[4 * h :]
            step = np.zeros_like(p)
            step[2 * h : -2 * h] = -0.06 * bend
            lack = np.clip(margin - look(room, p), 0, margin)
            push = np.c_[look(push_x, p), look(push_y, p)] * lack[:, None]
            push = np.stack([np.convolve(v, np.ones(5) / 5, "same") for v in push.T], 1)
            push[:2] = push[-2:] = 0
            if len(at):  # the checkpoint collects within 30 m, so stay inside 13 m: room for a small mistake
                gap = spot - p[at]
                far = np.hypot(*gap.T)
                push[at] += gap * np.clip(far - 13, 0, None)[:, None] / np.maximum(far, 1)[:, None]
            p += np.clip(step, -1, 1) + 0.3 * push
    return p


def heights(key, info):
    """Ground height in metres, smoothed with the same filter the game uses."""
    n = info["pixels"]
    raw = np.fromfile(ROADS / key / "h.raw", np.uint8).reshape(n, n).astype(float)
    rows = (ROADS / key / "blur.txt").read_text().splitlines()
    blur = [[float(v) for v in row.split()] for row in rows] or [
        [0.03, 0.12, 0.03],
        [0.12, 0.40, 0.12],
        [0.03, 0.12, 0.03],
    ]
    out = np.zeros_like(raw)
    for y, row in enumerate(blur):
        for x, share in enumerate(row):
            shift = ((len(blur) - 1) // 2 - y, (len(row) - 1) // 2 - x)
            out += share * np.roll(raw, shift, (0, 1))
    return out * info["vt"]


def plan(key, info):
    """Route over the road through every checkpoint. Off-road and steep ground cost more."""
    store = ROADS / key / "route.json"
    if store.exists():
        return json.loads(store.read_text())
    n, hz = info["pixels"], info["hz"]
    road = np.fromfile(ROADS / key / "r.raw", np.uint8).reshape(n, n) == 255
    depth = _edge_distance(road)
    high = heights(key, info)
    steep = np.hypot(
        np.roll(high, -1, 1) - np.roll(high, 1, 1), np.roll(high, -1, 0) - np.roll(high, 1, 0)
    ) / (2 * hz)
    cost = np.choose(depth, [6.0, 1.6, 1.15, 1.0]) + 8.0 * np.clip(steep - 0.2, 0, 2)
    hold, drag = ground(key, n)
    cost = (cost * (1 + drag) / np.clip(hold, 0.2, 1.2) ** 0.5).tolist()

    def snap(p):
        """The nearest road cell within reach of the checkpoint, else the spot itself."""
        cx, cy = round(p[0] / hz), round(p[1] / hz)
        reach = int(20 / hz)
        best = min(
            (
                (math.hypot(dx, dy) - 0.5 * depth[(cy + dy) % n, (cx + dx) % n], dx, dy)
                for dx in range(-reach, reach + 1)
                for dy in range(-reach, reach + 1)
                if depth[(cy + dy) % n, (cx + dx) % n]
            ),
            default=(0, 0, 0),
        )
        return cx + best[1], cy + best[2]

    nodes = [(round(info["start"][0] / hz), round(info["start"][1] / hz))]
    nodes += [snap(g) for g in info["guide"]]
    cells = [nodes[0]]
    for a, b in zip(nodes, nodes[1:]):
        parent, costs, heap = {a: None}, {a: 0.0}, [(0.0, 0.0, a)]
        while heap:
            _, c, node = heapq.heappop(heap)
            if c != costs[node]:
                continue
            if node == b:
                break
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                q = (node[0] + dx, node[1] + dy)
                g = c + cost[q[1] % n][q[0] % n] * (1.41421 if dx and dy else 1)
                if g < costs.get(q, math.inf):
                    costs[q], parent[q] = g, node
                    heapq.heappush(heap, (g + math.dist(q, b), g, q))
        leg = []
        while node is not None:
            leg.append(node)
            node = parent[node]
        cells += leg[::-1][1:]
    path = np.array(cells, float) * hz
    # smooth the grid's stair steps, then space the points evenly (2 m)
    k = max(1, round(8 / hz))
    for _ in range(3):
        pad = np.pad(path, ((k, k), (0, 0)), "edge")
        path = np.stack([pad[i : len(pad) - 2 * k + i] for i in range(2 * k + 1)])
        path = path.mean(0)

    def even(path):
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
        at = np.arange(0, s[-1], 2.0)
        return np.c_[np.interp(at, s, path[:, 0]), np.interp(at, s, path[:, 1])], s[-1]

    grid, length = even(path)
    room = edge_metres(road, hz)
    route, length = even(racing_line(grid, room, hz, info["goals"], MARGIN))
    ij = np.floor(route / hz + 0.5).astype(int) % n
    f = route / hz - np.floor(route / hz)
    lo = np.floor(route / hz).astype(int)
    z = sum(
        high[(lo[:, 1] + b) % n, (lo[:, 0] + a) % n]
        * np.abs(1 - a - f[:, 0])
        * np.abs(1 - b - f[:, 1])
        for a in (0, 1)
        for b in (0, 1)
    )
    out = dict(
        z=z.round(2).tolist(),
        hold=hold[ij[:, 1], ij[:, 0]].round(2).tolist(),
        drag=drag[ij[:, 1], ij[:, 0]].round(2).tolist(),
        route=route.round(2).tolist(),
        length_m=round(float(length), 1),
        off_share=round(1 - float(road[ij[:, 1], ij[:, 0]].mean()), 3),
    )
    store.write_text(json.dumps(out))
    return out


if __name__ == "__main__":
    require_dev()
    if sys.argv[1:] == ["fetch"]:
        found, left = fetch()
        print(len(found), "roads,", len(left), "left out")
    roads = load()
    with ProcessPoolExecutor() as pool:
        routes = list(pool.map(plan, roads, roads.values()))
    for (k, v), r in zip(roads.items(), routes):
        print(
            f"{k:22}{v['split']:9}{r['length_m']:8.0f} m  needs "
            f"{r['length_m'] / v['target_s']:5.1f} m/s  off {r['off_share']:.2f}"
        )
