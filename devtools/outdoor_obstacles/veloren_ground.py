"""Automatic lessons from our loopback Veloren pilot. See docs/veloren-ground-feasibility.md.

Coordinates are Veloren x, y, z (up), camera heading clockwise from +y.
Only the training recorder asks for blocks. The student sees the JPEG alone.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import tempfile
import time
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "veloren")]
from luanti_ground import RELS, label  # noqa: E402

R = 16  # extent in each dimension of the pilot's sample
SIDE = 2 * R + 1


class Ground:
    def __init__(self, pos, blocks):
        if not blocks or len(blocks) != SIDE**3 or set(blocks) - set(".#~?"):
            raise ValueError("Missing or invalid terrain. Rebuild the Veloren pilot.")
        self.origin = tuple(math.floor(c) - R for c in pos)
        self.blocks = blocks

    def get(self, x, y, z):
        x, y, z = x - self.origin[0], y - self.origin[1], z - self.origin[2]
        if not (0 <= x < SIDE and 0 <= y < SIDE and 0 <= z < SIDE):
            return "?"
        return self.blocks[(z * SIDE + y) * SIDE + x]

    def standing(self, x, y, z):
        return (
            self.get(x, y, z - 1) == "#"
            and self.get(x, y, z) == self.get(x, y, z + 1) == "."
        )

    def ray(self, pos, angle, offset):
        x, y, h = pos
        z = round(h)
        dx, dy = math.sin(angle), math.cos(angle)
        for i in range(1, 25):
            d = i * 0.25
            a = math.floor(x + dx * d + dy * offset)
            b = math.floor(y + dy * d - dx * offset)
            foot, head = self.get(a, b, z), self.get(a, b, z + 1)
            if "?" in (foot, head) or "~" in (foot, head):
                return None, d
            if head == "#":
                return "wall", d
            if foot == "#":
                over = self.get(a, b, z + 2)
                if over != ".":
                    return ("wall" if over == "#" else None), d
                z += 1
                continue
            # A single discontinuity, not the sum of steps down a staircase.
            for _ in range(4):
                below = self.get(a, b, z - 1)
                if below == "#":
                    break
                if below != ".":
                    return None, d
                z -= 1
            else:
                return "edge", d
        return "open", 6.0

    def answers(self, pos, heading):
        if abs(pos[2] - round(pos[2])) > 0.1 or not self.standing(
            math.floor(pos[0]), math.floor(pos[1]), round(pos[2])
        ):
            return []
        rows = []
        for rel in RELS:
            angle = heading + math.radians(rel)
            hits = [self.ray(pos, angle, w) for w in (-0.3, 0, 0.3)]
            d = min(s for _, s in hits)
            first = {k for k, s in hits if s == d} - {"open"}
            if len(first) > 1 or None in first:
                continue
            kind = label(next(iter(first), "open"), d)
            if kind:
                rows.append(
                    dict(label=kind, rel=rel, metres=d, at=[round(c, 3) for c in pos])
                )
        return rows


def candidates(frame, rng):
    """Survey nearby loaded terrain before moving. Favor scarce edge and wall examples."""
    ground = Ground(frame.pos, frame.ground)
    cx, cy, cz = map(math.floor, frame.pos)
    groups = {k: [] for k in ("edge", "wall", "open")}
    for _ in range(900):
        x, y = cx + rng.randint(-14, 14), cy + rng.randint(-14, 14)
        z = next(
            (h for h in range(cz + 14, cz - 13, -1) if ground.standing(x, y, h)), None
        )
        if z is None:
            continue
        p = x + 0.5, y + 0.5, z
        angle = rng.uniform(-math.pi, math.pi)
        ways = ground.answers(p, angle)
        if len(ways) == 3:
            kinds = {w["label"] for w in ways}
            groups[next(k for k in groups if k in kinds)].append((p, angle))
    for i in range(max(map(len, groups.values()))):
        for group in groups.values():
            if i < len(group):
                yield group[i]


def settled(window, pos=None, heading=None, timeout=30):
    """Wait for placement, camera turn, loading and a second matching, stationary frame."""
    end = time.monotonic() + timeout
    previous = None
    while time.monotonic() < end:
        frame = window.next(max(0.1, end - time.monotonic()))
        if frame is None:
            if window.proc.poll() is not None or pos is None:
                raise RuntimeError("No frame from the local pilot. Check pilot.log.")
            return None
        if frame.ground is None:
            raise RuntimeError("Rebuild the pilot with ground support.")
        if frame.dead:
            raise RuntimeError("Character died during recording.")
        if pos is not None and (
            math.dist(frame.pos, pos) > 0.35
            or math.cos(frame.heading - heading) < 0.999
        ):
            previous = None
            continue
        if frame.speed > 0.08 or frame.picture.std() < 8:
            previous = None
            continue
        if (
            previous is not None
            and frame.tick > previous.tick
            and math.dist(previous.pos, frame.pos) < 0.03
            and previous.ground == frame.ground
        ):
            return frame
        previous = frame
    return None


def collect(window, out, count, rng):
    frame = settled(window, timeout=1800)
    if frame is None:
        raise RuntimeError("No settled starting position")
    window.send(safe=True)
    total = 0
    used = set()
    with (out / "tries.jsonl").open("x") as log:
        for p, angle in candidates(frame, rng):
            if p in used:
                continue
            used.add(p)
            window.send(
                go=[*p[:2], p[2] + 0.25], look=[math.sin(angle), math.cos(angle)]
            )
            moved = settled(window, p, angle, timeout=30)
            if moved is None:
                continue
            # Never label from the candidate position. Use the actual frame.
            rows = Ground(moved.pos, moved.ground).answers(moved.pos, moved.heading)
            if len(rows) != 3:
                continue
            name = f"{total:06d}.jpg"
            if not cv2.imwrite(
                str(out / name),
                moved.picture[..., ::-1],
                [cv2.IMWRITE_JPEG_QUALITY, 90],
            ):
                raise OSError(name)
            for row in rows:
                log.write(json.dumps({"file": name, **row}) + "\n")
            log.flush()
            total += 1
            print(name, moved.pos, [w["label"] for w in rows], flush=True)
            if total == count:
                return
    raise RuntimeError(
        f"Only {total} of {count} poses captured. Partial output retained."
    )


def main():
    from picture_env import Window
    from quest_env import Server

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pictures", type=int, default=20)
    ap.add_argument("--port", type=int, default=14182)
    ap.add_argument(
        "--seed",
        type=int,
        default=41,
        help="Sampling RNG only. Server uses its built-in map.",
    )
    a = ap.parse_args()
    if a.pictures < 1 or not 1024 <= a.port <= 64535:
        ap.error("Require a positive count and port 1024 through 64535")
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="veloren-ground-") as tmp:
        home = Path(tmp).resolve()
        name = "Lesson"
        # Server waits for an INFO readiness line even when this shell hides it.
        os.environ["RUST_LOG"] = "info"
        server = Server(0, a.port, home / "server", helper=name)
        try:
            cfg = home / "client" / "voxygen" / "settings.ron"
            cfg.parent.mkdir(parents=True)
            cfg.write_text(LOW, encoding="utf-8")
            with Window(
                a.port, name, home / "client", log=out / "pilot.log", ground=True
            ) as window:
                collect(window, out, a.pictures, random.Random(a.seed))
        finally:
            server.close()
    rows = [json.loads(line) for line in (out / "tries.jsonl").read_text().splitlines()]
    counts = {k: sum(r["label"] == k for r in rows) for k in ("open", "wall", "edge")}
    (out / "done.json").write_text(json.dumps(counts))


LOW = """(audio: (output: Off), show_disclaimer: false,
graphics: (window: (size: (896,504), maximised: false),
terrain_view_distance: 5, entity_view_distance: 6, lod_distance: 0,
sprite_render_distance: 30, lod_detail: 80, particles_enabled: false,
render_mode: (aa: r#None, cloud: Flat, reflection: Low, fluid: Low, lighting: Lambertian,
shadow: r#None, bloom: Off, upscale_mode: (factor: 0.7))))
"""

if __name__ == "__main__":
    main()
