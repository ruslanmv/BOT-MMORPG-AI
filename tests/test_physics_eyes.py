import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "learning_lab"))
import physics_eyes as pe  # noqa: E402


def test_time_to_contact_is_the_wait_until_the_next_incident_capped():
    inc = [{"t": 10.0}, {"t": 20.0}]
    assert pe.ttc_of(8.5, inc) == 1.5
    assert pe.ttc_of(12.0, inc) == pe.CAP  # 8 s away: nothing soon
    assert pe.ttc_of(25.0, inc) == pe.CAP


def test_a_picture_that_grows_in_the_middle_looms_and_one_that_shrinks_does_not():
    rng = np.random.default_rng(0)
    base = cv2.resize(
        (rng.random((45, 80)) * 255).astype(np.uint8),
        (320, 180),
        interpolation=cv2.INTER_LINEAR,
    )
    base = cv2.cvtColor(cv2.GaussianBlur(base, (7, 7), 0), cv2.COLOR_GRAY2BGR)
    zoom = cv2.resize(base[9:171, 16:304], (320, 180))  # 10 % closer
    assert pe.looming(base, zoom) > 0 > pe.looming(zoom, base)
