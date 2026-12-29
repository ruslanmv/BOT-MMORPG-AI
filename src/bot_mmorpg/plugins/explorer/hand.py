"""Tested explorer, part of the app. Do not edit: written by devtools/explore/to_app.py from luanti_wood/player.py
at 251e531, the version that passed its final (docs/explore-engine.md)."""

from __future__ import annotations

import math
import threading
import time

DEG_PER_PX = 0.2  # Luanti: mouse_sensitivity 0.2 at the normal field of view


class Hand(threading.Thread):
    """Moves the mouse smoothly to where the player wants to look (limited speed), one move per game picture.

    The game reads the pointer once per picture and puts it back to the middle. A move that lands between the two is
    lost, and with it our sense of direction. So the next move goes out right after the last one was taken.
    """

    def __init__(self, game, speed=1.0, pitch=0.0):
        super().__init__(daemon=True)
        self.g, self.speed, self.lock = game, speed, threading.Lock()
        self.yaw = 0.0  # degrees turned to the right since the start
        self.pitch = pitch  # degrees looking down
        self.want = (0.0, pitch)
        self.max_speed, self.gain = 260.0, 11.0  # degrees per second, eagerness
        self.live, self.fx, self.fy = True, 0.0, 0.0
        self.frame = 1 / 30  # seconds per game picture, measured while turning
        self.past = [(time.perf_counter(), 0.0, pitch)]

    def aim(self, yaw, pitch):
        with self.lock:
            self.want = (yaw, max(-86.0, min(86.0, pitch)))

    def now(self):
        with self.lock:
            return self.yaw, self.pitch

    def at(self, when):
        """Where we looked at that moment."""
        with self.lock:
            for t, yaw, pitch in reversed(self.past):
                if t <= when:
                    return yaw, pitch
            return self.past[0][1], self.past[0][2]

    def gap(self):
        with self.lock:
            return self.want[0] - self.yaw, self.want[1] - self.pitch

    def run(self):
        taken = time.perf_counter()
        fresh = (
            False  # the game has just taken a move: the safe moment for the next one
        )
        while self.live:
            with self.lock:
                ey, ep = self.want[0] - self.yaw, self.want[1] - self.pitch
            dist = math.hypot(ey, ep)
            if dist < 0.12:
                fresh = False
                time.sleep(0.004)
                continue
            if fresh:
                dt = min(0.12, self.frame) * self.speed
                step = min(dist * (1 - math.exp(-self.gain * dt)), self.max_speed * dt)
                self.fx += ey / dist * step / DEG_PER_PX
                self.fy += ep / dist * step / DEG_PER_PX
                px, py = round(self.fx), round(self.fy)
                h = min(1.0, 250 / max(1, abs(px)), 140 / max(1, abs(py)))
                px, py = round(px * h), round(py * h)
                self.fx, self.fy = self.fx - px, self.fy - py
                if h < 1:
                    self.fx = self.fy = 0.0
                if not (px or py):  # wait for the rest of a pixel
                    time.sleep(0.004)
                    continue
            else:  # find the rhythm of the game with one pixel, which may get lost
                px, py = (
                    ((ey > 0) - (ey < 0), 0)
                    if abs(ey) >= abs(ep)
                    else (0, (ep > 0) - (ep < 0))
                )
            self.g.mouse(px, py)
            while self.live and not self.g.mouse_taken():
                time.sleep(0.0012)
            now = time.perf_counter()
            if fresh:
                self.frame += 0.3 * (min(0.25, now - taken) - self.frame)
            taken, fresh = now, True
            with self.lock:
                self.yaw += px * DEG_PER_PX
                self.pitch += py * DEG_PER_PX
                self.past = [*self.past[-40:], (now, self.yaw, self.pitch)]
