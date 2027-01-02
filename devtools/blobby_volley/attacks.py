"""Alternative service tactics, and paired practice fixtures for v2."""

from bot_mmorpg.plugins.gameplay.volley_driver import PRACTICE, situation
from .matches import teacher as previous, paired
from .second_engine import Session, OPPONENTS

FINAL = paired(OPPONENTS, (24, 17, 8), (5101, 5102))
EXHIBITION = dict(opponent="reduced", seed=52, player=0, server=0, points=15, delay=18)
LESSONS = paired(PRACTICE, (24, 17, 8), (302,))


def teacher(state):
    """Run up, toss to the open court and time the follow-through.

    Only coaching code. The policy sees neither these targets nor the
    selected tactic. Derive toss origin from the first observed contact.
    """
    x, y, bx, by, vx, vy, _, _, serve, live = situation(state)
    right = state["side"] == "right"
    raw = state["raw"]
    rival = 800 - raw[1] if right else raw[5]
    touches = raw[16 + right]
    if serve:
        if y >= 455:
            target = 168
            jump = abs(target - x) <= 2.25
        else:
            target = 190
            jump = y > 405 if x % 4.5 == 0 else rival >= 630
    elif (
        live
        and touches == 1
        and 2.15 < vx < 2.61
        and bx < 435
        and abs(bx - 200 - (1 + (vy + 12.9) / 0.287) * vx) < 2
    ):
        # A long toss for deep receivers, a fast short jump otherwise.
        if vx < 2.25:
            target, jump = 308, vy > 1.55
        elif vx < 2.45:
            target, jump = 321.5, vy > 4.16
        else:
            target, jump = 346.5, vy > 1.91
        if vy > 10.5:
            target = 360
    elif (
        live
        and touches == 1
        and 380 < bx < 400
        and 238 < by < 256
        and y < 220
        and 310 < x < 350
    ):
        # A short toss can clip the top of the net.
        target, jump = 360, True
    else:
        return previous(state)
    move = int(target - x > 2.25) - int(x - target > 2.25)
    return (-move if right else move), int(jump)


def match(config, policy, examples=None, trace=None):
    if examples is not None and (
        config["opponent"] not in PRACTICE or not 100 <= config["seed"] <= 999
    ):
        raise ValueError("Only practice lessons")
    if trace is not None and (
        config["opponent"] not in PRACTICE or not 17 <= config["seed"] <= 99
    ):
        raise ValueError("Only practice videos")
    from bot_mmorpg.plugins.gameplay.volley_attack import features

    session = Session(**config)
    try:
        s = session.state
        if trace is not None:
            trace.append(s)
        while not s["done"]:
            move, jump = policy(s)
            if examples is not None:
                if policy is not teacher:
                    raise ValueError("Expected the teaching policy")
                examples.append(
                    (*features(s), 1 + (-move if config["player"] else move), jump)
                )
            s = session.step(move, jump)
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
