"""Draw a StarCraft II demonstration match as a top-down map view video from the game's own data.

The Linux AI package has no graphics, so this renders what the game reported: the map's walkable
area and height, and every unit and building position logged by ``demo.py --positions`` (ours in
blue, enemies in red, only while our side could see them; known enemy buildings stay shown).
Buildings are squares, units are dots, flying units have a ring. No captions or overlay: the
video studio adds its own. Output: 30 fps, 1280x720 H.264 + a .json with provenance.

  python3 devtools/sc2/render_mapview.py RUN.positions.jsonl.gz --seconds 60 --out view.mp4
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

W, H, FPS = 1280, 720, 30
OURS, ENEMY, MINERAL = (74, 163, 255), (255, 84, 72), (110, 220, 255)


def load(path: Path):
    rows = [json.loads(line) for line in gzip.open(path, "rt") if line.strip()]
    return rows[0], rows[1:]


def background(m: dict):
    px, py, pw, ph = m["playable"]
    path = np.array(m["pathing"], dtype=np.uint8)  # [y][x]
    height = np.array(m["height"], dtype=np.float32)
    sub_p = path[py : py + ph, px : px + pw]
    sub_h = height[py : py + ph, px : px + pw]
    lo, hi = float(sub_h.min()), float(sub_h.max()) or 1.0
    shade = (sub_h - lo) / max(hi - lo, 1.0)
    img = np.zeros((ph, pw, 3), dtype=np.float32)
    ground = np.stack([58 + 50 * shade, 66 + 55 * shade, 52 + 40 * shade], axis=-1)
    cliff = np.stack([18 + 20 * shade, 20 + 20 * shade, 26 + 22 * shade], axis=-1)
    img = np.where(sub_p[..., None] > 0, ground, cliff)
    img = np.flipud(img)  # game y grows upward
    scale = min((H - 20) / ph, (W - 20) / pw)
    size = (int(pw * scale), int(ph * scale))
    tile = Image.fromarray(img.astype(np.uint8)).resize(size, Image.NEAREST)
    canvas = Image.new("RGB", (W, H), (10, 12, 16))
    ox, oy = (W - size[0]) // 2, (H - size[1]) // 2
    canvas.paste(tile, (ox, oy))

    def to_px(x: float, y: float) -> tuple[float, float]:
        return ox + (x - px) * scale, oy + (py + ph - y) * scale

    d = ImageDraw.Draw(canvas)
    for x, y in m.get("minerals", []):
        cx, cy = to_px(x, y)
        d.rectangle(
            [cx - scale * 0.45, cy - scale * 0.3, cx + scale * 0.45, cy + scale * 0.3],
            fill=MINERAL,
        )
    return canvas, to_px, scale


def interp(snaps: list, t: float) -> list:
    """Units at game time t: linear between the two nearest snapshots, matched by unit id."""
    i = max(
        0,
        min(
            len(snaps) - 2,
            next((k for k, s in enumerate(snaps) if s["t"] > t), len(snaps) - 1) - 1,
        ),
    )
    a, b = snaps[i], snaps[i + 1]
    f = (
        0.0
        if b["t"] == a["t"]
        else min(1.0, max(0.0, (t - a["t"]) / (b["t"] - a["t"])))
    )
    out = []
    for side in ("own", "enemy"):
        nxt = {r[6]: r for r in b[side]}
        for r in a[side]:
            q = nxt.get(r[6])
            x, y = (
                (r[1] + (q[1] - r[1]) * f, r[2] + (q[2] - r[2]) * f)
                if q
                else (r[1], r[2])
            )
            out.append((side, r[0], x, y, r[3], r[4], r[5], r[7]))
    return out


def render(src: Path, out: Path, seconds: float) -> dict:
    m, snaps = load(src)
    bg, to_px, scale = background(m)
    total = snaps[-1]["t"]
    frames = int(seconds * FPS)
    ff = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    for k in range(frames):
        t = total * k / max(frames - 1, 1)
        img = bg.copy()
        d = ImageDraw.Draw(img)
        units = interp(snaps, t)
        units.sort(key=lambda u: (not u[5], u[6]))  # buildings first, flyers last
        for side, _name, x, y, hp, structure, flying, radius in units:
            col = OURS if side == "own" else ENEMY
            if hp < 1.0:
                col = tuple(int(c * (0.55 + 0.45 * hp)) for c in col)
            cx, cy = to_px(x, y)
            r = max(2.0, radius * scale)
            if structure:
                d.rectangle(
                    [cx - r, cy - r, cx + r, cy + r], fill=col, outline=(15, 15, 20)
                )
            else:
                r = max(2.5, r)
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
                if flying:
                    d.ellipse(
                        [cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2],
                        outline=(240, 240, 255),
                        width=1,
                    )
        ff.stdin.write(img.tobytes())
    ff.stdin.close()
    ff.wait()
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    meta = {
        "schema": "bot-gameplay-capture.v1 (draft)",
        "what": "top-down map view drawn from the game's own data (StarCraft II Linux AI package has no graphics): "
        "walkable area + height, every unit/building position logged twice per game-second; ours blue, "
        "enemies red (only while visible; known enemy buildings stay), buildings squares, flyers ringed; no overlay",
        "source": src.name, "video": out.name, "sha256": sha, "fps": FPS, "size": f"{W}x{H}",
        "seconds": seconds, "game_seconds": total, "speed": round(total / seconds, 2),
        "game_time_of_frame": "frame k shows game time game_seconds * k / (fps*seconds - 1)",
        "label": "demonstration (not the frozen final evaluation)",
    }  # fmt: skip
    out.with_suffix(".json").write_text(json.dumps(meta, indent=1))
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("positions")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    print(json.dumps(render(Path(a.positions), Path(a.out), a.seconds)))


if __name__ == "__main__":
    main()
