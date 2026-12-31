"""Imitation from the teacher's corrections, including off-line recoveries."""

from bot_mmorpg.plugins.gameplay.dust_driver import WIDTHS


def fit(rows):
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(614)
    net = nn.Sequential(
        nn.Linear(WIDTHS[0], 32),
        nn.ReLU(),
        nn.Linear(32, 32),
        nn.ReLU(),
        nn.Linear(32, 6),
    )

    def export():
        return {
            "format": "dust-mlp.v1",
            "layers": [
                dict(w=m.weight.detach().tolist(), b=m.bias.detach().tolist())
                for m in net
                if isinstance(m, nn.Linear)
            ],
        }

    control = export()
    # Reflect the local coordinate system and swap left/right actions.
    data = torch.tensor(rows, dtype=torch.float32)
    mirror = data.clone()
    mirror[:, [0, 3, 5]] *= -1
    mirror[:, 7] = 2 - mirror[:, 7]
    data = torch.cat((data, mirror))
    opt = torch.optim.AdamW(net.parameters(), lr=0.005)
    for epoch in range(50):
        if epoch == 35:
            opt.param_groups[0]["lr"] = 0.001
        for indices in torch.randperm(len(data)).split(256):
            sample = data[indices]
            y = net(sample[:, :7])
            loss = nn.functional.cross_entropy(y[:, :3], sample[:, 7].long())
            loss += nn.functional.cross_entropy(y[:, 3:], sample[:, 8].long())
            opt.zero_grad()
            loss.backward()
            opt.step()
    return control, export()
