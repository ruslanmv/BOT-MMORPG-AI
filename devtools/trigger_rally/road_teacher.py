"""A rule-based driver for any road: look further ahead when fast, brake before bends."""

import math

import numpy as np

NAMES = "base per gain damp grip brake top slide pedal ease air ramp".split()
# look-ahead base and per m/s, steering gain, yaw damping, grip, braking, top speed,
# steering into a slide, hardest brake pedal, less gas while sliding, jump and ramp limit
START = (9.4, 0.71, 1.19, 0.23, 12.0, 6.5, 52.0, 0.0, 0.3, 0.3, 8.0, 20.0)


def speeds(road, grip, brake, top, air=14.0, ramp=1e9):
    """Fastest safe speed at each route point (2 m apart), braking in time for bends."""
    v = np.minimum(top, np.sqrt(max(grip, 0.5) * road.hold / np.maximum(np.abs(road.bend), 1e-4)))
    v = np.minimum(v, np.sqrt(max(air, 1.0) / np.maximum(road.crest, 1e-4)))
    v = np.minimum(v, np.sqrt(max(ramp, 1.0) / np.maximum(road.ramp, 1e-4)))
    for i in range(len(v) - 2, -1, -1):
        v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 4.0 * max(brake, 0.5) * min(1.2, road.hold[i])))
    return v


def teacher(params=START, profile=None):
    """`profile`: learned safe speed at each route point, from road_laps.py."""
    base, per, gain, damp, grip, brake, top, slide, pedal, ease, air, ramp = params
    cache = {}

    def policy(road, i, s):
        if road.key not in cache:
            cache[road.key] = (
                speeds(road, grip, brake, top, air, ramp) if profile is None else profile
            )
        want = cache[road.key]
        v = math.hypot(s[5], s[6])
        n = len(road.route)
        j = min(n - 1, i + max(2, round((base + per * v) / 2)))
        tx, ty = road.route[j] - s[:2]
        dx, dy = s[3:5]
        angle = math.atan2(dy * tx - dx * ty, dx * tx + dy * ty)
        slip = math.atan2(dx * s[6] - dy * s[5], dx * s[5] + dy * s[6]) if v > 3 else 0.0
        turn = max(-1.0, min(1.0, gain * angle - damp * s[7] + slide * slip))
        error = want[min(n - 1, i + round(v * 0.15 / 2))] - v
        gas = max(0.0, min(1.0, 0.5 + 0.6 * error) - ease * max(0.0, abs(slip) - 0.1))
        press = max(0.0, min(pedal, -0.35 * error - 0.25))
        return turn, max(0.0, gas), press

    return policy
