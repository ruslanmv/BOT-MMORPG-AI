"""The rule of the shared-eyes test (docs/experts-design.md) is judged as written."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).parents[1] / "devtools" / "outdoor_obstacles"))
import experts_test as t  # noqa: E402


def _run(shared=0.90, added=0.90, share=0.6):
    a = {"auc": 0.90}
    return {
        "wall": {"wall": a},
        "edge": {"edge": a},
        "shared": {"wall": a, "edge": {"auc": shared}},
        "added": {"edge": {"auc": added}},
        "seconds_shared": share,
        "seconds_two_networks": 1.0,
    }


def test_the_rule():
    ok = t.verdict([_run()] * 3)
    assert ok["shared_passes"] and ok["adding_passes"]
    assert not t.verdict([_run()] * 2)["shared_passes"]
    assert not t.verdict([_run(shared=0.87)] * 3)["shared_passes"]
    assert not t.verdict([_run(share=0.75)] * 3)["shared_passes"]
    assert not t.verdict([_run(added=0.87)] * 3)["adding_passes"]


def test_frozen_eyes_do_not_change():
    torch = t.torch
    torch.manual_seed(0)
    m = t.Eyes.__new__(t.Eyes)
    torch.nn.Module.__init__(m)
    m.body = torch.nn.Sequential(torch.nn.Conv2d(3, 96, 1), torch.nn.BatchNorm2d(96), torch.nn.AdaptiveAvgPool2d((5, 8)))  # fmt: skip
    m.mean, m.std = torch.zeros(1), torch.ones(1)
    m.heads = torch.nn.ModuleDict({"edge": t.WayEyes().head})
    before = {k: v.clone() for k, v in m.body.state_dict().items()}
    x = torch.randint(0, 255, (96, 3, 144, 256), dtype=torch.uint8)
    y, known = torch.zeros(96, 2, 3), torch.ones(96, 3)
    y[:20, 1] = 1
    t.fit(m, [1], x, y, known, torch.Generator().manual_seed(0), epochs=1, body=False)
    assert all((before[k] == v).all() for k, v in m.body.state_dict().items())
