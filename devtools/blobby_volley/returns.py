"""A coach for receiving serves, practice corrections and a new sealed comparison."""

from functools import partial
import numpy as np

from bot_mmorpg.plugins.gameplay.volley_driver import PRACTICE, situation, approaches
from bot_mmorpg.plugins.gameplay import volley_return as player
from .matches import teacher as basic, paired
from .third_engine import Session, OPPONENTS

FINAL = paired(OPPONENTS, (24, 17, 8), (6301, 6302))
EXHIBITION = dict(opponent="reduced", seed=54, player=0, server=0, points=15, delay=18)
LESSONS = paired(PRACTICE, (24, 17, 8), (352,))
DIAGNOSTIC = paired(PRACTICE, (24, 17, 8), (341,))
CORRECTIONS = [
    c for c in paired(PRACTICE, (17, 8), (353,)) if c["player"] != c["server"]
]


def teacher(state):
    """Cushion a first return towards the net, then run into the falling ball."""
    x, y, bx, by, vx, vy, _, landing, serve, live = situation(state)
    right = state["side"] == "right"
    raw = state["raw"]
    rival = 800 - raw[1] if right else raw[5]
    touches = raw[16 + right]
    if serve:
        if y >= 455:
            target, jump = 168, abs(168 - x) <= 2.25
        else:
            target = 190
            jump = y > 405 if x % 4.5 == 0 else (rival >= 630 or y > 432)
    elif (
        live
        and touches == 1
        and 2.15 < vx < 2.61
        and bx < 435
        and abs(bx - 200 - (1 + (vy + 12.9) / 0.287) * vx) < 2
    ):
        # A receiver rushing at the net can be beaten by a higher lob.
        if vx < 2.25:
            target, jump = 308, vy > 1.55
        elif 2.44 < vx < 2.48:
            target, jump = 360, vy > 3.62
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
        target, jump = 360, True
    elif live and touches == 0 and landing < 400:
        low, _, _ = approaches(bx, by, vx, vy)
        target, jump = low - (381 - low) / 23, False
    elif live and touches == 1 and landing < 510 and -1 < vx < 4.8:
        mid, at = player.mid_contact(bx, by, vx, vy)
        if not (0 < at <= 98 and 255 < mid <= 401):
            return basic(state)
        target, jump = (mid - 69 if at > 4 else 360), at <= 32
    else:
        return basic(state)
    move = int(target - x > 2.25) - int(x - target > 2.25)
    return (-move if right else move), int(jump)


def match(config, policy, examples=None, trace=None):
    if examples is not None and config not in LESSONS + CORRECTIONS:
        raise ValueError("Only practice lessons")
    if trace is not None and (
        config["opponent"] not in PRACTICE or not 17 <= config["seed"] <= 99
    ):
        raise ValueError("Only practice videos")
    session = Session(**config)
    try:
        s = session.state
        if trace is not None:
            trace.append(s)
        while not s["done"]:
            action = policy(s)
            if examples is not None:
                # The correction belongs to the observed state, even on a
                # student's bad approach. Never label the terminal screen.
                move, jump = action if policy is teacher else teacher(s)
                examples.append(
                    (
                        *player.features(s),
                        1 + (-move if config["player"] else move),
                        jump,
                    )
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


def fit(rows):
    """Train from demonstrations, then correct a student on fresh practice serves."""
    rows = np.asarray(rows, dtype=np.float32)
    if (
        rows.ndim != 2
        or len(rows) == 0
        or rows.shape[1] != len(player.FIELDS) + 2
        or not np.isfinite(rows).all()
        or not np.isin(rows[:, -2], (0, 1, 2)).all()
        or not np.isin(rows[:, -1], (0, 1)).all()
    ):
        raise ValueError("Invalid training rows")
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(75)
    net = nn.Sequential(
        nn.Linear(len(player.FIELDS), 64),
        nn.ReLU(),
        nn.Linear(64, 64),
        nn.ReLU(),
        nn.Linear(64, 5),
    )

    def export():
        return dict(
            schema=player.SCHEMA,
            features=list(player.FIELDS),
            layers=[
                (v.T if v.ndim == 2 else v).detach().tolist() for v in net.parameters()
            ],
        )

    initial = export()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.003)
    loss = nn.CrossEntropyLoss()
    for stage, epochs in enumerate((28, 32)):
        if stage:
            corrections = []
            policy = partial(player.predict, player.load_model(export()))
            for config in CORRECTIONS:
                match(config, policy, corrections)
            rows = np.concatenate((rows, np.asarray(corrections, dtype=np.float32)))
        data = torch.as_tensor(rows)
        toss = (data[:, 3] > 0) & (data[:, 30] < 0.5)
        weights = (
            1
            + 35 * data[:, 0]
            + 9 * toss.float()
            + 10 * (toss & (data[:, 33] > -0.99)).float()
            + 2 * data[:, 3]
        )
        for epoch in range(epochs):
            if stage and epoch in (14, 26):
                optimizer.param_groups[0]["lr"] *= 0.2
            for ids in torch.multinomial(weights, 65536, True).split(512):
                batch = data[ids]
                y = net(batch[:, :-2])
                err = loss(y[:, :3], batch[:, -2].long()) + loss(
                    y[:, 3:], batch[:, -1].long()
                )
                optimizer.zero_grad(set_to_none=True)
                err.backward()
                optimizer.step()
    return initial, export()
