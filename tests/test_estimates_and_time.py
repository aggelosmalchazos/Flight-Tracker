import pytest

from flight_tracker import estimates, timeutil
from flight_tracker.airports import load as load_airports
from tests.conftest import AIRPORTS

DB = load_airports(AIRPORTS)


@pytest.mark.parametrize("km,scheduled", [
    (300, 1.0),       # ATH-SKG, scheduled ~1h00
    (1050, 2.0),      # ATH-FCO, scheduled ~2h00
    (1904, 2.92),     # ATH-BCN, scheduled ~2h55
    (5540, 7.33),     # LHR-JFK, scheduled ~7h20
    (8754, 11.33),    # LAX-NRT, scheduled ~11h20
])
def test_block_time_tracks_real_schedules(km, scheduled):
    """Within 20 minutes of the published block time on every calibration leg."""
    assert estimates.block_hours(km) == pytest.approx(scheduled, abs=0.34)


def test_block_time_is_continuous():
    """Stepped speed bands made a 4,100 km flight shorter than a 3,900 km one."""
    for km in (500, 1000, 2000, 4000, 8000, 16000):
        below, above = estimates.block_hours(km - 1), estimates.block_hours(km + 1)
        assert above - below < 0.01, f"discontinuity at {km} km"


def test_block_time_of_zero_distance():
    assert estimates.block_hours(0) == 0.0
    assert estimates.block_hours(None) == 0.0


def test_block_time_is_monotonic():
    values = [estimates.block_hours(km) for km in range(1, 20000, 17)]
    assert values == sorted(values)


def test_carbon_scales_with_cabin():
    economy = estimates.co2_kg(8754, "Economy")
    business = estimates.co2_kg(8754, "Business")
    first = estimates.co2_kg(8754, "First")
    assert economy < business < first
    assert business / economy == pytest.approx(2.9, abs=0.1)


def test_carbon_haul_bands():
    assert estimates.haul(500) == "short-haul"
    assert estimates.haul(4000) == "long-haul"
    assert estimates.haul(500, domestic=True) == "domestic"


def test_carbon_cabin_shorthands():
    assert estimates.co2_kg(5000, "J") == estimates.co2_kg(5000, "Business")
    assert estimates.co2_kg(5000, "Y") == estimates.co2_kg(5000, "Economy")
    # An unrecognised cabin falls back to economy rather than failing.
    assert estimates.co2_kg(5000, "Nonsense") == estimates.co2_kg(5000, "Economy")


def test_carbon_zero_distance():
    assert estimates.co2_kg(0, "Economy") == 0.0


def test_car_equivalent():
    assert estimates.car_km_equivalent(170.4) == pytest.approx(1000, abs=1)


# --- time ---------------------------------------------------------------

def resolve(date, dep_time, arr_time, dep, dest, arr_date=""):
    from flight_tracker.geo import great_circle_km
    a, b = DB.get(dep), DB.get(dest)
    km = great_circle_km((a.lat, a.lng), (b.lat, b.lng))
    return timeutil.resolve(date, dep_time, arr_time, a, b, arr_date, km)


def test_duration_from_local_times():
    """ATH 06:30 -> BCN 08:25 is 2h55, not the 1h55 the clock suggests."""
    result = resolve("2017-08-18", "06:30", "08:25", "ATH", "BCN")
    assert result["duration_hours"] == pytest.approx(2.9167, abs=0.01)
    assert result["duration_measured"] is True
    assert result["timezone_shift_hours"] == -1


def test_daylight_saving_is_respected():
    """ATH-LHR is a 2h offset in January and 2h in July; the date matters."""
    winter = resolve("2025-01-15", "14:05", "17:20", "ATH", "LHR")
    summer = resolve("2025-07-15", "14:05", "17:20", "ATH", "LHR")
    assert winter["timezone_shift_hours"] == -2
    assert summer["timezone_shift_hours"] == -2
    # DXB does not observe DST, so the shift from LHR does change.
    assert resolve("2025-01-15", "09:00", "19:00", "LHR", "DXB")["timezone_shift_hours"] == 4
    assert resolve("2025-07-15", "09:00", "19:00", "LHR", "DXB")["timezone_shift_hours"] == 3


def test_arrival_date_inferred_across_the_date_line():
    result = resolve("2025-06-10", "11:50", "15:05", "LAX", "NRT")
    assert result["arr_date"] == "2025-06-11"
    assert result["duration_hours"] == pytest.approx(11.25, abs=0.01)
    assert result["timezone_shift_hours"] == 16
    assert result["overnight"] is True


def test_eastbound_lands_the_same_day():
    result = resolve("2025-06-12", "17:00", "10:30", "NRT", "LAX")
    assert result["duration_hours"] == pytest.approx(9.5, abs=0.01)
    assert result["arr_date"] == "2025-06-12"


def test_explicit_arrival_date_is_honoured():
    result = resolve("2025-06-10", "23:00", "01:00", "ATH", "FCO",
                     arr_date="2025-06-11")
    assert result["arr_date"] == "2025-06-11"


def test_red_eye_detection():
    assert resolve("2025-06-11", "17:25", "05:40", "JFK", "LHR")["red_eye"]
    assert resolve("2025-03-01", "23:30", "06:15", "DXB", "LHR")["red_eye"]
    # A daytime long-haul that crosses the date line is not a red-eye.
    assert not resolve("2025-06-10", "11:50", "15:05", "LAX", "NRT")["red_eye"]
    assert not resolve("2017-08-18", "06:30", "08:25", "ATH", "BCN")["red_eye"]


def test_impossible_times_are_flagged_not_hidden():
    result = resolve("2025-06-12", "13:00", "17:55", "NRT", "LAX")
    assert result["duration_suspect"] is True


def test_timezone_shift_without_any_times():
    """The shift is a property of the route, so it works with no times."""
    result = resolve("2025-08-01", "", "", "ATH", "BCN")
    assert result["timezone_shift_hours"] == -1
    assert result["duration_hours"] is None
    assert result["duration_measured"] is False


@pytest.mark.parametrize("text,expected", [
    ("07:10", (7, 10)), ("0710", (7, 10)), ("7:10", (7, 10)),
    ("23:59", (23, 59)), ("07.10", (7, 10)),
])
def test_time_parsing(text, expected):
    parsed = timeutil.parse_time(text)
    assert (parsed.hour, parsed.minute) == expected


@pytest.mark.parametrize("text", ["", None, "nonsense", "25:00", "07:99"])
def test_bad_times_return_none(text):
    assert timeutil.parse_time(text) is None


def test_part_of_day():
    assert timeutil.part_of_day(timeutil.parse_time("07:00")) == "Morning"
    assert timeutil.part_of_day(timeutil.parse_time("13:00")) == "Afternoon"
    assert timeutil.part_of_day(timeutil.parse_time("19:00")) == "Evening"
    assert timeutil.part_of_day(timeutil.parse_time("02:00")) == "Night"
