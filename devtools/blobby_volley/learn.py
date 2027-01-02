"""Fit movement and jump heads together on the same recorded ticks."""

import numpy as np
from bot_mmorpg.plugins.gameplay.volley_driver import FIELDS


def fit(rows, epochs=65, *, attack=False):
    if attack:
        from bot_mmorpg.plugins.gameplay.volley_attack import (
            FIELDS as fields,
            SCHEMA as schema,
        )
    else:
        fields, schema = FIELDS, "blobby-volley.mlp.v1"
    rows = np.asarray(rows, dtype=np.float32)
    if (
        rows.ndim != 2
        or len(rows) == 0
        or rows.shape[1] != len(fields) + 2
        or not np.isfinite(rows).all()
        or not np.isin(rows[:, -2], (0, 1, 2)).all()
        or not np.isin(rows[:, -1], (0, 1)).all()
    ):
        raise ValueError("Invalid training rows")
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(75)
    data = torch.as_tensor(rows)
    net = nn.Sequential(
        nn.Linear(len(fields), 64),
        nn.ReLU(),
        nn.Linear(64, 64),
        nn.ReLU(),
        nn.Linear(64, 5),
    )

    def export():
        return dict(
            schema=schema,
            features=list(fields),
            layers=[
                (v.T if v.ndim == 2 else v).detach().tolist() for v in net.parameters()
            ],
        )

    initial = export()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.003)
    # Serves are rare and timing is critical. Balance the demonstration
    # sampler rather than relaxing the win condition.
    serve = data[:, 9] > 0
    contacts = (data[:, 16] == 1) & (data[:, 6] > 2.4 / 13) & (data[:, 6] < 2.5 / 13)
    weights = 1 + 50 * serve.float() + 8 * contacts.float()
    if attack:
        # Learn both tosses. A single mistimed direction change can turn
        # an ace into a lob, so oversample the last approach to contact.
        toss = (
            (data[:, 16] == 1)
            & (data[:, 6] > 2.15 / 13)
            & (data[:, 6] < 2.61 / 13)
            & (data[:, 41] < 0.5)
        )
        weights = (
            1
            + 55 * serve.float()
            + 10 * toss.float()
            + 20 * (toss & (data[:, 7] > 9 / 13)).float()
        )
    loss = nn.CrossEntropyLoss()
    for epoch in range(epochs):
        if epoch == int(epochs * 0.75):
            optimizer.param_groups[0]["lr"] *= 0.15
        for indices in torch.multinomial(weights, 65536, True).split(512):
            batch = data[indices]
            y = net(batch[:, :-2])
            err = loss(y[:, :3], batch[:, -2].long()) + loss(
                y[:, 3:], batch[:, -1].long()
            )
            optimizer.zero_grad(set_to_none=True)
            err.backward()
            optimizer.step()
    return initial, export()
