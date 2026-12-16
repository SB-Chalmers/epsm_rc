"""estimate_window_orientation_split follows the plan's aspect ratio (rc#213)."""

import pytest

from epsm_rc.solar import estimate_window_orientation_split


def test_square_plan_keeps_the_half_and_half_split():
    split = estimate_window_orientation_split(30.0)
    assert split["south"] + split["north"] == pytest.approx(15.0)
    assert split["east"] == split["west"] == pytest.approx(7.5)
    assert split["south"] == pytest.approx(1.5 * split["north"])


@pytest.mark.parametrize("ratio", [0.5, 2.0, 3.0])
def test_long_facades_get_their_share(ratio):
    split = estimate_window_orientation_split(40.0, aspect_ratio=ratio, south_bias=1.0)
    assert split["south"] + split["north"] == pytest.approx(40.0 * ratio / (1 + ratio))
    assert sum(split.values()) == pytest.approx(40.0)
    assert split["east"] == pytest.approx(split["west"])


@pytest.mark.parametrize("ratio", [0.0, -1.0, float("nan")])
def test_non_positive_ratio_is_refused(ratio):
    with pytest.raises(ValueError, match="aspect_ratio"):
        estimate_window_orientation_split(10.0, aspect_ratio=ratio)
