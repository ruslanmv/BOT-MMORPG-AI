"""Private Warm Up route-planning smoke. No driving or learning."""

import math
import json
import hashlib
import time
import heapq
from xml.etree import ElementTree
from PIL import Image

from .fetch import FILE_HASHES, target, verify_asset, require_dev

ROOT = target("warmup")
RADIUS = 30
STEP = 0.5


def read():
    for name in FILE_HASHES:
        if name.startswith("warmup/"):
            verify_asset(name)
    level = ElementTree.parse(ROOT / "warmup.level")
    track = level.find("terrain")
    race = level.find("race")
    with Image.open(ROOT / track.attrib["heightmap"]) as height:
        map_size = height.width * float(track.attrib["horizontalscale"])
    with Image.open(ROOT / track.attrib["roadmap"]) as image:
        if image.mode != "L" or image.width != image.height:
            raise ValueError("Warm Up requires its square grayscale road map")
        n = image.width
        cells = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes()
    scales = tuple(map(float, race.attrib["coordscale"].split(",")))

    def position(raw):
        return tuple(v * s for v, s in zip(map(float, raw.split(",")), scales))

    start = position(race.find("startposition").attrib["pos"])
    checkpoints = [
        position(cp.attrib["coords"])
        for cp in race.findall("checkpoint")
        if "notes" not in cp.attrib
    ]
    return start, checkpoints, n, cells, map_size


def search(a, b, step, road):
    # Convert exact checkpoint centers to the unwrapped world grid. The
    # official bitmap repeats. Keep a single tile for planning on Warm Up.
    def grid(pt):
        out = tuple(round(p / step) for p in pt)
        if any(abs(q * step - p) > 1e-6 for q, p in zip(out, pt)):
            raise ValueError("A center is not on the Warm Up grid")
        return out

    src = grid(a)
    dst = grid(b)
    if not road(*src) or not road(*dst):
        raise ValueError("Checkpoint is outside the road mask")
    parent = {src: None}
    costs = {src: 0.0}
    heap = [(0.0, 0.0, src)]
    while heap:
        _, cost, node = heapq.heappop(heap)
        if cost != costs[node]:
            continue
        if node == dst:
            path = []
            while node is not None:
                path.append(tuple(p * step for p in node))
                node = parent[node]
            return path[::-1]
        x, y = node
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                u, v = x + dx, y + dy
                if not (dx or dy) or not road(u, v):
                    continue
                if dx and dy and (not road(u, y) or not road(x, v)):
                    continue
                ng = cost + math.hypot(dx, dy)
                if ng < costs.get((u, v), math.inf):
                    costs[u, v] = ng
                    parent[u, v] = node
                    heapq.heappush(heap, (ng + math.dist((u, v), dst), ng, (u, v)))
    raise ValueError("No continuous road across checkpoint centers")


def evaluate(path, remaining, cells, n, size):
    def index(p):
        return min(n - 1, math.floor((p % size) * n / size + 0.5))

    reached = offroad = count = 0
    length = 0.0
    for a, b in zip(path, path[1:]):
        length += math.dist(a, b)
        k = math.ceil(math.dist(a, b) / STEP)
        for t in range(1, k + 1):
            point = tuple(p + (q - p) * t / k for p, q in zip(a, b))
            px, py = map(index, point)
            offroad += cells[py * n + px] != 255
            count += 1
            if (
                reached < len(remaining)
                and math.dist(remaining[reached], point) < RADIUS
            ):
                reached += 1
    return dict(
        checkpoints_after_start=reached,
        offroad_samples=offroad,
        samples=count,
        length_m=round(length, 3),
        waypoints=len(path),
        route_sha256=hashlib.sha256(
            json.dumps(path, separators=(",", ":")).encode()
        ).hexdigest(),
    )


def course():
    start, points, n, cells, size = read()
    first = 0
    while first < len(points) and math.dist(start, points[first]) < RADIUS:
        first += 1
    remaining = points[first:]

    def road(x, y):
        return 0 <= x < n and -n <= y < 0 and cells[(y + n) * n + x] == 255

    straight = [start, *remaining]
    plan = [start]
    for a, b in zip(straight, straight[1:]):
        plan.extend(search(a, b, size / n, road)[1:])
    return straight, plan, remaining, first, cells, n, size


def smoke():
    straight, plan, remaining, first, cells, n, size = course()
    baseline = evaluate(straight, remaining, cells, n, size)
    planned = evaluate(plan, remaining, cells, n, size)
    ok = (
        len(remaining) > 0
        and planned["offroad_samples"] == 0
        and baseline["offroad_samples"] > 0
        and planned["checkpoints_after_start"]
        == baseline["checkpoints_after_start"]
        == len(remaining)
    )
    return dict(
        stage="Warm Up",
        track_sha256=FILE_HASHES["warmup/warmup.level"],
        mandatory=len(remaining) + first,
        credited_at_spawn=first,
        straight=baseline,
        road=planned,
        planned_route_pass=ok,
    )


if __name__ == "__main__":
    require_dev()
    start = time.process_time()
    r = smoke()
    repeat = smoke()
    stop = time.process_time()
    print(
        json.dumps(
            dict(
                **r,
                identical_repeat=r == repeat,
                avg_cpu_ms=round((stop - start) * 500, 2),
            ),
            indent=2,
        )
    )
    raise SystemExit(0 if r == repeat and r["planned_route_pass"] else 1)
