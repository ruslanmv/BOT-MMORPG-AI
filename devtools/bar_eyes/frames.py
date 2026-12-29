"""Made-up game pictures with red health bars of every size, and with the things that look like one. No game picture in it. 1920 x 1080.

    python devtools/bar_eyes/frames.py sheet.jpg [first seed]      # look at them first

``frame(seed)`` -> picture, [{"box": x0, y0, x1, y1 of the red that shows, "size": near / far, "covered": bool, "fill": 0..1}]. ``frame(seed, 0)`` has no bar.
Taken from the PC's numbers: red bars 25 to 86 pixels long and about a tenth as high, missed ones of 60 and 150 pixels, a colour near saturation 165 in
full light, the level beside it. Invented: everything else.
"""

from __future__ import annotations

import sys

import cv2
import numpy as np

W, H = 1920, 1080


def noise(r, cells: int, w: int = W, h: int = H) -> np.ndarray:
    """Soft noise -1..1 with about ``cells`` bumps across."""
    n = r.normal(0, 1, (max(2, cells * h // w) + 1, cells + 1)).astype(np.float32)
    return np.clip(cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC) / 2, -1, 1)


def colour(h, s, v) -> np.ndarray:
    return cv2.cvtColor(np.uint8([[[h % 180, np.clip(s, 0, 255), np.clip(v, 0, 255)]]]), cv2.COLOR_HSV2BGR)[0, 0].astype(np.float32)  # fmt: skip


def land(r) -> np.ndarray:
    """Sky above, ground below: grass, rock, sand or a red evening."""
    kind = r.integers(5)
    sky = [colour(105, 90, 235), colour(110, 40, 210), colour(12, 120, 230), colour(120, 120, 60), colour(100, 60, 245)][kind]  # fmt: skip
    ground = [colour(42, 150, 150), colour(15, 40, 130), colour(20, 90, 205), colour(50, 110, 60), colour(8, 130, 150)][kind]  # fmt: skip
    edge = H * r.uniform(0.2, 0.5) + 90 * noise(r, 6, W, 8)[3]
    y = np.arange(H, dtype=np.float32)[:, None]
    m = np.clip((y - edge[None]) / 6, 0, 1)[..., None]
    im = sky * (1 - m) + ground * m
    rough = 26 * noise(r, 12) + 16 * noise(r, 60) + 14 * noise(r, 320)
    im = im + rough[..., None] * (0.25 + 0.75 * m)
    if kind == 2:  # clouds of a red evening
        im += (np.clip(noise(r, 5), 0, 1) * (1 - m[..., 0]))[..., None] * np.float32([-60, -50, 25])  # fmt: skip
    return im


def shape(im, points, c, light=None) -> None:
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.int32(points)], 255, cv2.LINE_AA)
    x, y, w, h = cv2.boundingRect(np.int32(points))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    a = (m[y0:y1, x0:x1] / 255.0)[..., None].astype(np.float32)
    part = c + (0 if light is None else light[y0:y1, x0:x1, None])
    im[y0:y1, x0:x1] = im[y0:y1, x0:x1] * (1 - a) + part * a


def fire(im, r, x, y, size) -> None:
    for _ in range(int(r.integers(12, 30))):
        px, py, s = x + r.normal(0, size / 3), y - abs(r.normal(0, size / 2)), size * r.uniform(0.08, 0.3)  # fmt: skip
        c = colour(int(r.integers(0, 24)), int(r.integers(150, 256)), int(r.integers(190, 256)))  # fmt: skip
        t = np.linspace(0, 2 * np.pi, 14)
        shape(im, np.stack([px + np.cos(t) * s * r.uniform(0.4, 0.8), py + np.sin(t) * s], 1), c)  # fmt: skip


def cloth(im, r, x, y, size) -> None:
    h, w = size * r.uniform(0.5, 1.6), size * r.uniform(0.5, 1.6)
    p = np.float32([[x, y], [x + w, y + r.normal(0, 15)], [x + w * r.uniform(0.7, 1), y + h], [x + w * r.uniform(0, 0.3), y + h * r.uniform(0.7, 1)]])  # fmt: skip
    folds = 30 * np.sin(np.arange(W, dtype=np.float32) / r.uniform(5, 16))[None] + 20 * noise(r, 30)  # fmt: skip
    shape(im, p, colour(int(r.integers(-6, 7)), int(r.integers(140, 235)), int(r.integers(120, 245))), folds)  # fmt: skip


def flowers(im, r, x, y, size) -> None:
    for _ in range(int(r.integers(6, 30))):
        c = colour(int(r.integers(-8, 9)), int(r.integers(130, 240)), int(r.integers(170, 256)))  # fmt: skip
        cv2.ellipse(im, (int(x + r.normal(0, size)), int(y + r.normal(0, size / 4))), (int(r.integers(3, 15)), int(r.integers(2, 8))), int(r.integers(180)), 0, 360, c.tolist(), -1, cv2.LINE_AA)  # fmt: skip


def strip(im, r, x, y, size) -> None:
    """A rope, a ribbon, the edge of a roof: long and thin, but tilted, uneven or shaded."""
    a, n, t = np.radians(r.normal(0, 14)), size * r.uniform(1, 4), r.uniform(4, 22)
    d, q = np.float32([np.cos(a), np.sin(a)]) * n, np.float32([-np.sin(a), np.cos(a)]) * t  # fmt: skip
    p = np.float32([x, y])
    shade = 26 * noise(r, 25) + 10 * noise(r, 200)
    shape(im, [p, p + d, p + d + q * r.uniform(0.6, 1), p + q], colour(int(r.integers(-6, 9)), int(r.integers(130, 230)), int(r.integers(140, 250))), shade)  # fmt: skip


def number(im, r, x, y, size) -> None:
    """Damage in red."""
    c = colour(int(r.integers(-4, 14)), 190, 255).tolist()
    cv2.putText(im, str(r.integers(10, 9999)), (int(x), int(y)), cv2.FONT_HERSHEY_DUPLEX, r.uniform(0.7, 2.2), c, int(r.integers(2, 5)), cv2.LINE_AA)  # fmt: skip


THINGS = (fire, cloth, flowers, strip, number)


def bar(im, r, x, y, length, high, fill) -> tuple:
    """Red from the left, the dark rest behind it, a thin dark edge (not always), the level beside or above."""
    x, y, high = int(x), int(y), max(3, int(high))
    n, red = int(length), max(3, int(length * fill))
    dark = im[y : y + high, x : x + n]
    im[y - 1 : y + high + 1, x - 1 : x + n + 1] *= 1 - r.choice((0.0, 0.35, 0.6))
    im[y : y + high, x : x + n] = dark * 0.35 + 12
    im[y : y + high, x : x + red] = colour(int(r.integers(-3, 4)), int(r.integers(148, 185)), int(r.integers(232, 256)))  # fmt: skip
    s = max(0.35, high / 14)
    at = (int(x - 104 * s), y + high) if r.random() < 0.5 else (x, y - int(high * 0.8))
    cv2.putText(im, f"Lv.{r.integers(1, 60)}", at, cv2.FONT_HERSHEY_SIMPLEX, s, (240, 240, 240), max(1, round(s * 2)), cv2.LINE_AA)  # fmt: skip
    return x, y, x + red, y + high


def frame(seed: int, bars: int | None = None):
    r = np.random.default_rng(seed)
    im, truth = land(r), []
    for _ in range(int(r.integers(2, 9))):
        THINGS[r.integers(len(THINGS))](im, r, r.uniform(0, W * 0.9), r.uniform(H * 0.15, H * 0.8), r.uniform(30, 260))  # fmt: skip
    taken = []
    for _ in range(int(r.integers(1, 4)) if bars is None else bars):
        length = float(np.exp(r.uniform(np.log(28), np.log(260))))
        high = np.clip(length * r.uniform(0.075, 0.12), 4, 20)
        fill = r.uniform(0.3, 1) if r.random() < 0.5 else 1.0
        x, y = r.uniform(120, W * 0.8 - 10 - length), r.uniform(H * 0.17, H * 0.8)
        if any(abs(y - b) < 90 and abs(x - a) < 330 for a, b in taken):
            continue
        taken.append((x, y))
        if r.random() < 0.4:  # something red right behind it
            THINGS[r.integers(4)](im, r, x + r.uniform(-0.3, 0.8) * length, y + r.uniform(-20, 40), r.uniform(40, 200))  # fmt: skip
        x0, y0, x1, y1 = bar(im, r, x, y, length, high, fill)
        shows, covered = np.ones(x1 - x0, bool), False
        if r.random() < 0.3:  # a trunk, a person, blades of grass in front of it
            c = [colour(12, 90, 90), colour(110, 60, 60), colour(42, 170, 130)][r.integers(3)]  # fmt: skip
            many = int(r.integers(2, 6)) if r.random() < 0.35 else 1
            for _ in range(many):
                w = (x1 - x0) * r.uniform(0.15, 0.5) / many
                a = r.uniform(x0 - w / 2, x1 - w / 2)
                shape(im, [(a, y0 - 40), (a + w, y0 - 38), (a + w, y1 + 60), (a, y1 + 60)], c, 12 * noise(r, 100))  # fmt: skip
                shows[max(0, int(a - x0) - 1) : max(0, int(a + w - x0) + 2)] = False
            covered = not shows.all()
        k = np.flatnonzero(shows)
        if len(k) >= 12 and len(k) >= 0.4 * len(shows):
            truth.append({"box": (x0 + int(k[0]), y0, x0 + int(k[-1]) + 1, y1), "length": x1 - x0, "size": "near" if x1 - x0 > 135 or y1 - y0 > 10 else "far", "covered": covered, "fill": round(float(fill), 2)})  # fmt: skip
        else:
            truth.append(
                {"box": (x0, y0, x1, y1), "size": "hidden"}
            )  # hardly there: neither right nor wrong
    im = np.clip(im + r.normal(0, 2, (H, W, 1)).astype(np.float32), 0, 255).astype(np.uint8)  # fmt: skip
    return cv2.GaussianBlur(im, (3, 3), r.uniform(0.3, 0.8)), truth


if __name__ == "__main__":
    first, tiles = int(sys.argv[2]) if len(sys.argv) > 2 else 1, []
    for s in range(first, first + 6):
        im, truth = frame(s)
        for t in truth:
            x0, y0, x1, y1 = t["box"]
            cv2.rectangle(im, (x0 - 8, y0 - 8), (x1 + 8, y1 + 8), (255, 255, 0), 1)
        tiles.append(cv2.resize(im, (960, 540), interpolation=cv2.INTER_AREA))
    cv2.imwrite(sys.argv[1], np.vstack([np.hstack(tiles[i : i + 2]) for i in (0, 2, 4)]))  # fmt: skip
