"""A rough map in the head (dev only): made from the picture and from how far we walked, nothing else.

see()   what the eyes tell (floor, walls, distances)  ->  1-block cells: free or wall
walk()  keys we hold + where we look                  ->  where we are (like walking with closed eyes)
way()   the cheapest way to a goal, or to the next unknown place
"""

from __future__ import annotations

import heapq
import math

import numpy as np

TX = math.tan(math.radians(72 / 2)) * 16 / 9
TY = math.tan(math.radians(72 / 2))
EYE, WALK = 1.62, 3.9  # height of the eyes, blocks per second
SKY, WALL, GROUND = range(3)
N = 161  # cells from side to side; we start in the middle


class Map:
    def __init__(self):
        self.x, self.z = (
            0.0,
            0.0,
        )  # east, north of the start; yaw 0 looks along +z, plus turns right
        self.score = np.zeros((N, N), np.float32)  # plus = free, minus = wall
        self.known = np.zeros((N, N), bool)
        self.been = np.zeros((N, N), np.float32)
        self.bump = {}
        x = ((np.arange(28) + 0.5) / 28 * 2 - 1) * TX
        y = (1 - (np.arange(16) + 0.5) / 16 * 2) * TY
        self.rx, self.ry = np.meshgrid(x, y)

    def back_at_start(self):
        """A new round: everybody is back at the start. What we learned about the place stays (a bit less sure)."""
        self.x, self.z = 0.0, 0.0
        self.been[:] = 0
        self.score = np.clip(self.score * 0.6, -1.5, 2.0)

    @staticmethod
    def cell(x, z):
        return round(x) + N // 2, round(z) + N // 2

    # -- where am I ------------------------------------------------------------------------------------------------
    @staticmethod
    def asked(keys, yaw, dt):
        """What the keys ask for: steps to the east and to the north."""
        f = ("w" in keys) - ("s" in keys)
        r = ("d" in keys) - ("a" in keys)
        n = math.hypot(f, r) or 1.0
        a = math.radians(yaw)
        return WALK * dt * (f * math.sin(a) + r * math.cos(a)) / n, WALK * dt * (
            f * math.cos(a) - r * math.sin(a)
        ) / n

    def walk(self, keys, yaw, dt, part=(1, 1)):
        """part: which part of the step really happened (steps.py)."""
        east, north = self.asked(keys, yaw, dt)
        if not (east or north) or part == (0, 0):
            return
        self.x += east * part[0]
        self.z += north * part[1]
        i, j = self.cell(self.x, self.z)
        if 0 <= i < N and 0 <= j < N:
            self.been[i, j] += dt
            self.score[i, j] = max(self.score[i, j], 3.0)
            self.known[i, j] = True

    def place(self, yaw, dist):
        a = math.radians(yaw)
        return self.x + dist * math.sin(a), self.z + dist * math.cos(a)

    # -- what do I see ---------------------------------------------------------------------------------------------
    def see(self, kinds, far, yaw, pitch):
        """kinds: P (3, 16, 28); far: distance along the ray (16, 28)."""
        k = kinds.argmax(0)
        p = math.radians(pitch)
        fwd = math.cos(p) + self.ry * math.sin(p)
        up = -math.sin(p) + self.ry * math.cos(p)
        flat = np.hypot(self.rx, fwd)
        slope = up / flat
        az = np.arctan2(self.rx, fwd) + math.radians(yaw)
        level = far / np.sqrt(1 + slope**2)  # distance over the ground
        floor = np.where(
            slope < -0.03, EYE / np.maximum(-slope, 0.03), 60.0
        )  # where this ray meets a flat floor
        free = np.zeros(28)
        for c in range(28):
            d, wall = 0.0, None
            for r in range(15, -1, -1):  # from the feet up
                if k[r, c] == GROUND and slope[r, c] < -0.03:
                    d = max(d, min(floor[r, c], 1.3 * level[r, c] + 1))
                elif k[r, c] == WALL:
                    top = min(
                        floor[r, c], 24.0
                    )  # a wall that stands on the floor begins before this
                    e = level[r, c]
                    if slope[r, c] * e > 0.9:  # above our head: a ceiling or a lamp
                        break
                    wall = min(max(e, d), top) if top > d else d
                    break
                else:
                    break
            d = min(d, 18.0)
            self.ray(
                az[8, c],
                wall if wall is not None and wall < 14 else None,
                d if wall is None else wall,
            )
            free[c] = wall if wall is not None else max(d, 6.0)
        return free

    def ray(self, a, wall, free):
        s, c = math.sin(a), math.cos(a)
        steps = np.arange(0.6, max(0.0, free - 0.7), 0.6)
        if len(steps):
            i = np.rint(self.x + steps * s).astype(int) + N // 2
            j = np.rint(self.z + steps * c).astype(int) + N // 2
            ok = (i >= 0) & (i < N) & (j >= 0) & (j < N)
            i, j = i[ok], j[ok]
            self.score[i, j] = np.minimum(self.score[i, j] + 0.5, 4.0)
            self.known[i, j] = True
        if wall is not None:
            i, j = self.cell(self.x + (wall + 0.35) * s, self.z + (wall + 0.35) * c)
            if 0 <= i < N and 0 <= j < N:
                self.score[i, j] = max(
                    self.score[i, j] - (0.8 if wall < 8 else 0.4), -3.0
                )
                self.known[i, j] = True

    def bumped(self, yaw):
        """We walk and nothing moves: there is something right in front of us."""
        for d in (1.0, 1.6):
            i, j = self.cell(*self.place(yaw, d))
            if 0 <= i < N and 0 <= j < N:
                self.score[i, j], self.known[i, j] = -4.0, True

    def tick_off(self, place):
        """We went to look there (or could not get there): not interesting any more."""
        i, j = self.cell(*place)
        self.known[max(0, i - 1) : i + 2, max(0, j - 1) : j + 2] = True

    def forget_far(self, r=5):
        """Nowhere left to look: look at the far places once more."""
        i, j = self.cell(self.x, self.z)
        keep = np.zeros_like(self.known)
        keep[max(0, i - r) : i + r + 1, max(0, j - r) : j + r + 1] = True
        self.known &= keep
        self.score[~keep] *= 0.5
        self.been[:] = 0

    # -- where to go -----------------------------------------------------------------------------------------------
    def way(self, goal=None, toward=None, reach=45):
        """List of places (x, z) from here to the goal; without a goal: to the best place at the edge of what we know."""
        wall = self.known & (self.score < -0.4)
        # a wall costs, it does not forbid: one wrong look must not close a door that is one block wide
        price = np.where(
            wall, np.where(self.score < -2.5, 40.0, 5.0 - 5.0 * self.score), 0.0
        )
        near = wall.copy()
        near[1:] |= wall[:-1]
        near[:-1] |= wall[1:]
        near[:, 1:] |= wall[:, :-1]
        near[:, :-1] |= wall[:, 1:]
        a = self.cell(self.x, self.z)
        b = self.cell(*goal) if goal else None
        cost, back, heap, best = {a: 0.0}, {}, [(0.0, a)], None
        ta = (
            None
            if toward is None
            else (math.sin(math.radians(toward)), math.cos(math.radians(toward)))
        )
        while heap:
            c, q = heapq.heappop(heap)
            if c > cost[q]:
                continue
            if b:
                v = math.dist(q, b)
                if best is None or v < best[0]:
                    best = (v, q)
                if v < 1.1:
                    break
            elif not self.known[q] and q != a:
                far = math.hypot(q[0] - N // 2, q[1] - N // 2)
                v = c - 0.5 * far
                if ta:
                    v -= 0.9 * ((q[0] - a[0]) * ta[0] + (q[1] - a[1]) * ta[1])
                if best is None or v < best[0]:
                    best = (v, q)
                continue  # don't plan through the unknown
            for dx, dz in (
                (1, 0),
                (-1, 0),
                (0, 1),
                (0, -1),
                (1, 1),
                (1, -1),
                (-1, 1),
                (-1, -1),
            ):
                n = (q[0] + dx, q[1] + dz)
                if (
                    abs(n[0] - a[0]) > reach
                    or abs(n[1] - a[1]) > reach
                    or not (0 <= n[0] < N and 0 <= n[1] < N)
                ):
                    continue
                if dx and dz and (wall[q[0] + dx, q[1]] or wall[q[0], q[1] + dz]):
                    continue
                s = math.hypot(dx, dz) * (
                    1
                    + price[n]
                    + 1.0 * near[n]
                    + (1.5 if not self.known[n] else 0)
                    + min(2.0, 0.6 * self.been[n])
                )
                if c + s < cost.get(n, 1e9):
                    cost[n] = c + s
                    back[n] = q
                    heapq.heappush(heap, (c + s, n))
        if best is None or best[1] == a:
            return []
        q, path = best[1], []
        while q != a:
            path.append((q[0] - N // 2, q[1] - N // 2))
            q = back[q]
        return path[::-1]

    def clear(self, x, z):
        """Can we walk there in a straight line?"""
        d = math.hypot(x - self.x, z - self.z)
        for s in np.arange(0.5, d, 0.5):
            i, j = self.cell(
                self.x + (x - self.x) * s / d, self.z + (z - self.z) * s / d
            )
            if self.known[i, j] and self.score[i, j] < -0.4:
                return False
        return True

    def picture(self, path=()):
        im = np.full((N, N, 3), 90, np.uint8)
        im[self.known & (self.score > 0)] = (220, 220, 220)
        im[self.known & (self.score < -0.4)] = (30, 30, 30)
        im[self.been > 0] = (120, 200, 120)
        for x, z in path:
            im[self.cell(x, z)] = (255, 160, 0)
        im[self.cell(self.x, self.z)] = (255, 0, 0)
        return im[:, ::-1].transpose(1, 0, 2)  # north up, east right
