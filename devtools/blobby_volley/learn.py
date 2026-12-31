"""Fit movement and jump heads together on the same recorded ticks."""

import numpy as np
from bot_mmorpg.plugins.gameplay.volley_driver import FIELDS


def fit(rows, epochs=42):
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(75)
    data = torch.as_tensor(np.asarray(rows, dtype=np.float32))
    if data.shape[1] != len(FIELDS) + 2 or not torch.isfinite(data).all():
        raise ValueError("Invalid training rows")
    net = nn.Sequential(
        nn.Linear(len(FIELDS), 32),
        nn.ReLU(),
        nn.Linear(32, 32),
        nn.ReLU(),
        nn.Linear(32, 5),
    )

    def export():
        return dict(
            schema="blobby-volley.mlp.v1",
            features=list(FIELDS),
            layers=[
                (v.T if v.ndim == 2 else v).detach().tolist() for v in net.parameters()
            ],
        )

    initial = export()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.005)
    # Serves are rare and timing is critical. Balance the demonstration
    # sampler rather than relaxing the win condition.
    serve = data[:, 9] > 0
    contacts = (data[:, 16] == 1) & (data[:, 6] > 2.4 / 13) & (data[:, 6] < 2.5 / 13)
    weights = 1 + 80 * serve.float() + 12 * contacts.float()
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
