"""Does OpenAI's VPT help our Genshin wall eyes? VPT's picture part (ImpalaCNN, frozen, no memory) gives each picture a description;
a small head learns "stuck within 2.5 s" from it. Against: the same head on the same network WITHOUT OpenAI's training (random weights).
The same data, areas and rule as learning_lab/eyes_from_luanti.py (runs that teleported left out; train / calibration at 6 % / test
areas). Offline, GPU; nothing steers, nothing is approved.

    python devtools/learning_lab/vpt_eyes.py --data .dev-data/datasets/genshin-walk --runs .dev-data/game_sessions --vpt H:/botmmo/basalt \\
        --out .dev-data/learning-lab/vpt-eyes
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    str(HERE.parents[0] / "outdoor_obstacles"),
    str(HERE.parents[0] / "windows_pc"),
]
import eyes_from_luanti as ef  # noqa: E402
import way_eyes as we  # noqa: E402


def vpt_net(vpt: Path, trained: bool):
    from basalt.vpt_lib.agent import MineRLAgent

    d = pickle.load(open(vpt / "vpt" / "foundation-model-1x.model", "rb"))
    pk, hk = d["model"]["args"]["net"]["args"], d["model"]["args"]["pi_head_opts"]
    hk["temperature"] = float(hk["temperature"])
    agent = MineRLAgent(device="cuda", policy_kwargs=pk, pi_head_kwargs=hk)
    if trained:
        agent.load_weights(str(vpt / "vpt" / "foundation-model-1x.weights"))
    return agent.policy.net.eval()


@torch.no_grad()
def features(net, X: torch.Tensor) -> np.ndarray:
    """X: uint8 (N, 3, H, W) -> one description per picture, the VPT input size 128 x 128 as its agent squeezes it."""
    out = []
    for i in range(0, len(X), 64):
        x = torch.nn.functional.interpolate(
            X[i : i + 64].float(), size=(128, 128), mode="area"
        )
        x = x.permute(0, 2, 3, 1)[:, None].cuda()  # (B, 1, 128, 128, 3)
        f = net.img_process(net.img_preprocess(x))
        out.append(f.reshape(len(x), -1).cpu().numpy())
    return np.concatenate(out)


def head(F_tr, y_tr, F_all, epochs: int = 40, seed: int = 0) -> np.ndarray:
    torch.manual_seed(seed)
    mu, sd = F_tr.mean(0), F_tr.std(0) + 1e-6
    xt = torch.tensor((F_tr - mu) / sd, dtype=torch.float32).cuda()
    yt = torch.tensor(y_tr, dtype=torch.float32).cuda()
    m = torch.nn.Sequential(torch.nn.Dropout(0.3), torch.nn.Linear(xt.shape[1], 128), torch.nn.ReLU(), torch.nn.Dropout(0.3), torch.nn.Linear(128, 1)).cuda()  # fmt: skip
    opt = torch.optim.AdamW(m.parameters(), 1e-3, weight_decay=1e-3)
    pos = torch.tensor(
        max(1.0, float((y_tr == 0).sum() / max(1, y_tr.sum()))), device="cuda"
    )
    for _ in range(epochs):
        for i in torch.randperm(len(xt)).split(256):
            loss = torch.nn.functional.binary_cross_entropy_with_logits(
                m(xt[i])[:, 0], yt[i], pos_weight=pos
            )
            opt.zero_grad()
            loss.backward()
            opt.step()
    m.eval()
    with torch.no_grad():
        return (
            torch.sigmoid(
                m(torch.tensor((F_all - mu) / sd, dtype=torch.float32).cuda())[:, 0]
            )
            .cpu()
            .numpy()
        )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--vpt", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--alarms", type=float, default=0.06)
    a = ap.parse_args(argv)
    sys.path[:0] = [str(a.vpt / d) for d in ("pydeps", "stubs", "code", "code/basalt")]
    import gentle

    gentle.begin("VPT as frozen eyes for Genshin walls")
    x, y, unseen, names, held, areas, calib, cal = ef.load(a.data, a.runs)
    X = ef.as_tensor(x)
    va, ca = unseen, calib & ~unseen
    tr = ~unseen & ~calib
    report = {"pictures": int(len(y)), "stuck": int(y.sum()), "areas_unseen": sorted(held), "areas_calibration": sorted(cal),
              "unseen_pictures": int(va.sum()), "unseen_stuck": int(y[va].sum())}  # fmt: skip
    for name, trained in (
        ("vpt_pretrained_frozen", True),
        ("vpt_random_frozen", False),
    ):
        F = features(vpt_net(a.vpt, trained), X)
        p = head(F[tr], y[tr], F)
        limit = we.limit_for(p[ca], y[ca], a.alarms)
        report[name] = we.numbers(p[va], y[va], limit) | {
            "limit": round(float(limit), 3),
            "feature_size": int(F.shape[1]),
        }
        print(json.dumps({name: report[name]}), flush=True)
    report["compare_deployed_eyes_run2"] = {
        "not_open_found": 0.934,
        "open_called_not_open": 0.085,
        "auc": 0.968,
    }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
