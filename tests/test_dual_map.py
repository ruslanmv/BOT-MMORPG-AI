"""Invented maps only. No account data, game or network."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map" / "checks")
)
from dual_map import locate, choose, Route  # noqa: E402


def test_zoom_pan_and_independent_anchor():
    local = np.array([[-24, -24], [24, -24], [0, 30], [25, 18]])
    big = local * 3 + [112, 189]
    assert locate(local, big) == pytest.approx((112, 189))
    big[-1, 0] += 8
    assert locate(local, big) is None
    assert locate(local[:3], big[:3]) is None
    assert locate(local, local[:, ::-1]) is None
    assert locate(local + 90, big) is None
    assert locate(local, local * 0) is None
    assert locate(local, local * np.nan) is None


def example():
    road = np.zeros((90, 90), bool)
    road[50, 10:81] = True
    routes = (
        Route("short", ((80, 50),), True),
        Route("bend", ((18, 50), (32, 34), (62, 34), (80, 50)), True),
    )
    return routes, dict(
        road=road,
        possible_drop=np.zeros_like(road),
        forbidden=np.zeros_like(road),
        gap=90,
    )


def test_lake_and_thin_stream_override_road_even_between_endpoints():
    routes, masks = example()
    assert choose((10, 50), routes, **masks) == "short"
    masks["forbidden"][48:53, 40] = True
    assert choose((10, 50), routes, **masks) == "bend"
    masks["forbidden"][37, 50] = True  # touches flank
    assert choose((10, 50), routes, **masks) is None


def test_artwork_is_a_hint_and_can_never_prove_a_cliff():
    routes, masks = example()
    masks["possible_drop"][50, 28:62] = True
    assert choose((10, 50), routes, **masks) == "bend"
    assert choose((10, 50), routes[:1], **masks) == "short"


def test_abstain_without_verified_return_alignment_or_current_view():
    routes, masks = example()
    assert choose(None, routes, **masks) is None
    assert choose((10, 50), [Route("one-way", ((30, 50),), False)], **masks) is None
    assert choose((10, 50), [Route("outside", ((121, 50),), True)], **masks) is None
    for gap in (None, float("nan"), 270):
        assert choose((10, 50), routes, **dict(masks, gap=gap)) is None
