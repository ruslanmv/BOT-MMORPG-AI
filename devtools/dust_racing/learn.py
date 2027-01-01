"""Imitation from the teacher's corrections, including off-line recoveries."""

from bot_mmorpg.plugins.gameplay.dust_driver import WIDTHS


def brake_labels(rows):
    """Re-label pedal decisions, preserving the original states and steering.

    The first driver got pinned after overshooting a hairpin on a development
    circuit. Teach earlier braking on tight bends without adding any of those
    development frames to the data.
    """
    for row in rows:
        _, magnitude, speed, _, distance, _, bend = row[:7]
        severity = max(magnitude * 2.5, bend * max(0, 1.8 - distance))
        limit = 1.13 - 0.64 * min(severity, 1)
        yield [*row[:-1], 1 + int(speed < limit) - int(speed > limit + 0.07)]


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
    data = torch.tensor(list(brake_labels(rows)), dtype=torch.float32)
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
