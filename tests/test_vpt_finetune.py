import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "learning_lab"))
sys.path.insert(0, str(ROOT / "devtools" / "outdoor_obstacles"))


def test_four_folds_put_every_area_in_test_once_and_never_overlap():
    import vpt_finetune as vf

    area_of = np.array([10, 10, 14, 16, 18, 33, 34, 35, 37, 38, 40, 42])
    seen_test = set()
    for k in range(4):
        tr, ca, te = vf.folds(area_of, k)
        assert not (tr & ca).any() and not (tr & te).any() and not (ca & te).any()
        assert tr.any() and ca.any() and te.any()
        seen_test |= set(area_of[te])
    assert seen_test == set(area_of)
