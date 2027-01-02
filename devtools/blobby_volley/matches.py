"""Teachers and paired native rollouts. No teacher functions are bundled with Play."""

from bot_mmorpg.plugins.gameplay.volley_driver import (
    Session,
    situation,
    features,
    approaches,
)

from itertools import product
from bot_mmorpg.plugins.gameplay.volley_driver import PRACTICE


def paired(opponents, delays, seeds):
    return [
        dict(opponent=o, delay=d, seed=s, player=p, server=v)
        for o, d, s, p, v in product(opponents, delays, seeds, (0, 1), (0, 1))
    ]


DEVELOPMENT = paired(("Union",), (24, 17), (1201, 1202))
FINAL = paired(("com_11", "gintonicV9"), (24, 17, 8), (4001, 4002))
EXHIBITION = dict(opponent="reduced", delay=18, seed=51, player=0, server=0, points=15)
LESSONS = [
    dict(opponent=o, delay=delay, seed=100 + i, player=p, server=v)
    for i, (o, delay, p, v) in enumerate(product(PRACTICE, (24, 17), (0, 1), (0, 1)))
]


def teacher(s):
    """Set up a short toss, close in near the net and spike. Cover the landing on defence."""
    x, y, bx, by, vx, vy, _, landing, serve, live = situation(s)
    target = 191
    jump = serve and abs(target - x) <= 2.25 and y > 432
    if live and landing < 400:
        target = landing - 18
    # A two-tick jump produces a gently rising set. Time the second
    # jump from the observed ball velocity, never from the game clock.
    low, high, when = approaches(bx, by, vx, vy)
    touches = s["raw"][16 if s["side"] == "left" else 17]
    if (
        live
        and touches == 1
        and 2.4 < vx < 2.5
        and bx < 425
        and abs(bx - 200 - (vy + 12.89) / 0.287 * vx) < 5
    ):
        target = 330.5 if bx < 400 else 360
        jump = vy > 2.2
    elif live and landing < 400 and touches == 0:
        # Cushion the first return to set up a second, attacking contact.
        target = low - (335 - low) / 22
    elif (
        live
        and touches == 1
        and landing < 500
        and -1 < vx < 4.5
        and 0 < when < 95
        and 135 < high < 390
    ):
        target = high - 51
        jump = when <= 32
    move = int(target - x > 2.25) - int(x - target > 2.25)
    return (-move if s["side"] == "right" else move), int(jump)


def simple(s):
    x, y, bx, by, *_ = situation(s)
    move = int(bx - x > 2.25) - int(x - bx > 2.25)
    return (-move if s["side"] == "right" else move), int(abs(bx - x) < 45 and by > 200)


def match(config, policy, examples=None, trace=None):
    if examples is not None and (
        config["opponent"] not in PRACTICE or not 100 <= config["seed"] <= 999
    ):
        raise ValueError("Use training fixtures for lessons")
    if trace is not None and (
        config["opponent"] not in PRACTICE or not 17 <= config["seed"] <= 99
    ):
        raise ValueError("Use practice fixtures for replays")
    session = Session(**config)
    try:
        s = session.state
        if trace is not None:
            trace.append(s)
        while not s["done"]:
            action = policy(s)
            if examples is not None:
                move, jump = teacher(s)
                examples.append(
                    (*features(s), 1 + (-move if config["player"] else move), jump)
                )
            s = session.step(*action)
            if trace is not None:
                trace.append(s)
        return dict(
            **config,
            won=s["won"],
            score=s["score"],
            rival=s["rival"],
            ticks=s["tick"],
            timeout=s["timeout"],
        )
    finally:
        session.close()
