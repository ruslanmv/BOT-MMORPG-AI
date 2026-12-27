"""How far did we really walk? Seen in the picture, not guessed from the keys (dev only).

The keys say "one step forward", but a wall may stop us or make us slide along it. Walls follow the block grid, so there are only four
honest answers for a step: all of it, only its east part, only its north part, or nothing. For each answer we work out how the old
picture would look from here (the eyes know the distances) and take the answer that fits the new picture best.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

TX = math.tan(math.radians(72 / 2)) * 16 / 9
TY = math.tan(math.radians(72 / 2))
W, H = 160, 90
PARTS = ((1, 1), (1, 0), (0, 1), (0, 0))


def turn(yaw, pitch):
    """Camera (right, up, forward) to world (east, up, north)."""
    a, p = math.radians(yaw), math.radians(pitch)
    y = [[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]
    x = [[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]]
    return np.array(y) @ np.array(x)


class Steps:
    def __init__(self, back=0.2, need=250, prior=0.5, share=0.0, looks=3):
        self.back, self.need, self.prior, self.share, self.looks = (
            back,
            need,
            prior,
            share,
            looks,
        )
        gx, gy = np.meshgrid(
            ((np.arange(W) + 0.5) / W * 2 - 1) * TX,
            (1 - (np.arange(H) + 0.5) / H * 2) * TY,
        )
        d = np.stack([gx, gy, np.ones_like(gx)], -1)
        self.dirs = (d / np.linalg.norm(d, axis=-1, keepdims=True)).astype(np.float32)
        ok = np.ones((H, W), bool)
        ok[: int(H * 0.08)] = ok[int(H * 0.86) :] = False  # clock and pocket bar
        ok[int(H * 0.6) :, W // 2 :] = False  # our own hand
        self.ok = ok
        self.reset()

    def reset(self):
        self.old = []  # (t, picture, turn, asked east, asked north): what the keys asked for, added up
        self.asked = [0.0, 0.0]
        self.part = (1, 1)
        self.costs = []

    @staticmethod
    def small(rgb):
        g = cv2.cvtColor(
            cv2.resize(rgb, (W, H), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY
        )
        return cv2.GaussianBlur(g, (3, 3), 0).astype(np.float32)

    def fits(self, small, far, now, old, moved):
        """Differences between the new picture and the old one seen from here, one per answer."""
        far = cv2.resize(far.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        rel = (old[2].T @ now).astype(np.float32)
        ray = (self.dirs * far[..., None]) @ rel.T
        out, seen = [], []
        for a, b in PARTS:
            h = old[2].T @ np.array([moved[0] * a, 0.0, moved[1] * b])
            p = ray + h.astype(np.float32)
            z = np.maximum(p[..., 2], 0.05)
            u = (p[..., 0] / z / TX + 1) / 2 * W - 0.5
            v = (1 - p[..., 1] / z / TY) / 2 * H - 0.5
            m = (
                self.ok
                & (p[..., 2] > 0.1)
                & (u > 0)
                & (u < W - 1)
                & (v > H * 0.08)
                & (v < H * 0.86)
                & ~((u > W / 2) & (v > H * 0.6))
            )
            seen.append((cv2.remap(old[1], u, v, cv2.INTER_LINEAR), m))
        both = np.logical_and.reduce([m for _, m in seen])
        if both.sum() < self.need:
            return None
        for w, _ in seen:
            d = np.abs(w - small)[both]
            out.append(float(np.minimum(d, 40).mean()))
        return out

    def step(self, t, small, far, yaw, pitch, east, north):
        """One look; east/north: what the keys asked for since the last look. Returns the parts of it that happened."""
        self.asked[0] += east
        self.asked[1] += north
        now = turn(yaw, pitch)
        self.fit = None
        ref = [q for q in self.old if t - q[0] >= self.back - 0.02]
        if ref and t - ref[-1][0] < 0.6:
            q = ref[-1]
            moved = (self.asked[0] - q[3], self.asked[1] - q[4])
            if math.hypot(*moved) > 0.35:
                f = self.fits(small, far, now, q, moved)
                if f:
                    self.fit = f
                    cost = np.array(
                        [f[0] * (1 - self.share) - self.prior, f[1], f[2], f[3]]
                    )
                    self.costs = (
                        self.costs[1 - self.looks :] + [cost]
                        if self.looks > 1
                        else [cost]
                    )
                    self.part = PARTS[int(np.argmin(sum(self.costs)))]
        self.old = [q for q in self.old if t - q[0] < 0.7] + [
            (t, small, now, *self.asked)
        ]
        return self.part
