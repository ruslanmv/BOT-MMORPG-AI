"""Paired, one-lap driving in the local game. No driving code in the student."""

import random

from bot_mmorpg.plugins.gameplay.dust_driver import Session, features

DEVELOPMENT = ("twister", "Western Valley", "Crossroads")
SEALED = ("Diamond", "curvastone", "Far Lands", "Radiator", "straight")


def teacher(state):
    error, magnitude, speed, yaw, distance, _, bend = features(state)
    correction = 30 * error - 7 * yaw
    steer = int(correction > 3) - int(correction < -3)
    # Slow down before sharp bends or when recovering from a sideways slide.
    severity = max(magnitude * 2.5, bend * max(0, 1.6 - distance))
    limit = 1.13 - 0.53 * min(severity, 1)
    return steer, int(speed < limit), int(speed > limit + 0.08)


def simple(state):
    err = features(state)[0] * 30
    return int(err > 5) - int(err < -5), 1, 0


def lap(track, policy, *, examples=None, noise=None, video_fd=None, trace=None):
    if track in SEALED and any(
        v is not None for v in (examples, noise, video_fd, trace)
    ):
        raise ValueError("No learning or recording on sealed tracks")
    rng = random.Random(noise)
    forced = 0
    off = 0
    session = Session(track=track, video_fd=video_fd)
    try:
        s = session.state
        while not s["done"]:
            action = policy(s)
            if trace is not None:
                trace(s, action)
            if examples is not None:
                turn, gas, brake = teacher(s)
                examples.append([*features(s), turn + 1, gas - brake + 1])
            if noise is not None:
                if not forced and rng.random() < 0.02:
                    forced, side = rng.randint(2, 6), rng.choice([-1, 1])
                if forced:
                    action = (side, *action[1:])
                    forced -= 1
            s = session.step(*action)
            off += 2 * int(s["offroad"])
        return dict(
            track=track,
            lap=s["lap"],
            ticks=s["tick"],
            off_ticks=off,
            passed=s["progress"],
            checkpoints=len(s["route"]),
        )
    finally:
        session.close()
