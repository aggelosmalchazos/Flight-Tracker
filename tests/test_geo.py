
import pytest

from flight_tracker import geo

ATH = (37.9364013672, 23.9444999695)
BCN = (41.2971, 2.07846)
LAX = (33.9425, -118.408)
NRT = (35.7647, 140.386)
JNB = (-26.1392, 28.246)


def test_great_circle_matches_known_distances():
    assert geo.great_circle_km(ATH, BCN) == pytest.approx(1904.5, abs=0.1)
    assert geo.great_circle_km(LAX, NRT) == pytest.approx(8753.8, abs=0.1)


def test_great_circle_is_symmetric_and_zero_for_same_point():
    assert geo.great_circle_km(ATH, BCN) == pytest.approx(geo.great_circle_km(BCN, ATH))
    assert geo.great_circle_km(ATH, ATH) == pytest.approx(0.0)


def test_midpoint_wraps_across_the_antimeridian():
    """The naive componentwise average put this midpoint over Africa."""
    lat, lng = geo.midpoint(LAX, NRT)
    assert lat == pytest.approx(47.65, abs=0.1)
    assert lng == pytest.approx(-168.24, abs=0.1)
    naive_lng = (LAX[1] + NRT[1]) / 2
    assert abs(naive_lng - lng) > 150


def test_midpoint_is_on_the_great_circle():
    mid = geo.midpoint(LAX, NRT)
    half = geo.great_circle_km(LAX, NRT) / 2
    assert geo.great_circle_km(LAX, mid) == pytest.approx(half, rel=1e-6)
    assert geo.great_circle_km(mid, NRT) == pytest.approx(half, rel=1e-6)


def test_normalize_lng():
    assert geo.normalize_lng(190) == pytest.approx(-170)
    assert geo.normalize_lng(-190) == pytest.approx(170)
    assert geo.normalize_lng(180) == pytest.approx(-180)
    assert geo.normalize_lng(0) == pytest.approx(0)


def test_crossing_detection():
    assert geo.crosses_antimeridian(LAX, NRT)
    assert not geo.crosses_antimeridian(ATH, BCN)
    assert geo.crosses_equator(ATH, JNB)
    assert not geo.crosses_equator(ATH, BCN)


def test_bounding_view_frames_across_the_dateline():
    lat, lng, spread = geo.bounding_view([LAX, NRT])
    # Averaging longitudes arithmetically gives +11 (over Africa); the
    # vector mean correctly lands in the Pacific.
    assert lng < -150 or lng > 150
    assert spread > 0


def test_bounding_view_handles_empty_and_single():
    assert geo.bounding_view([]) == (0.0, 0.0, 180.0)
    lat, lng, spread = geo.bounding_view([ATH])
    assert (lat, lng) == pytest.approx(ATH)
    assert spread == pytest.approx(0.0)


def test_antipode_round_trips():
    assert geo.antipode(geo.antipode(ATH)) == pytest.approx(ATH)


def test_bearing_cardinal_directions():
    assert geo.initial_bearing((0, 0), (10, 0)) == pytest.approx(0, abs=0.01)
    assert geo.initial_bearing((0, 0), (0, 10)) == pytest.approx(90, abs=0.01)
    assert geo.initial_bearing((0, 0), (-10, 0)) == pytest.approx(180, abs=0.01)


def test_earth_circumference_is_sane():
    assert pytest.approx(40030, abs=1) == geo.EARTH_CIRCUMFERENCE_KM
