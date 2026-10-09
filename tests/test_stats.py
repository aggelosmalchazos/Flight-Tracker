import pytest

from flight_tracker.flights import build_input, enrich_all
from flight_tracker.stats import compute

ROUTES = [
    # Two ATH-FCO round trips, one long-haul, one domestic, one cancelled.
    {"dep": "ATH", "dest": "FCO", "date": "2024-01-10", "flight_no": "A3680",
     "airline": "Aegean", "aircraft": "A320neo", "seat": "12A", "cabin": "Economy"},
    {"dep": "FCO", "dest": "ATH", "date": "2024-01-17", "flight_no": "A3681",
     "airline": "Aegean", "aircraft": "A320neo", "seat": "12C", "cabin": "Economy"},
    {"dep": "ATH", "dest": "FCO", "date": "2024-05-02", "flight_no": "A3680",
     "airline": "Aegean", "aircraft": "A321", "seat": "30B", "cabin": "Economy",
     "registration": "SX-NEA"},
    {"dep": "FCO", "dest": "ATH", "date": "2024-05-09", "flight_no": "A3681",
     "airline": "Aegean", "aircraft": "A321", "registration": "SX-NEA"},
    {"dep": "ATH", "dest": "JFK", "date": "2026-03-01", "flight_no": "A3990",
     "airline": "Aegean", "aircraft": "A350-900", "seat": "2A",
     "cabin": "Business", "dep_time": "11:45", "arr_time": "16:05",
     "delay_minutes": 25},
    {"dep": "ATH", "dest": "SKG", "date": "2026-03-20", "flight_no": "A3120",
     "airline": "Aegean", "aircraft": "Q400", "delay_minutes": 5},
    {"dep": "ATH", "dest": "LHR", "date": "2026-04-01", "flight_no": "A3600",
     "status": "cancelled"},
]


@pytest.fixture
def bundle(db):
    flights = enrich_all([build_input(r, db) for r in ROUTES], db)
    return compute(flights, db, {"home_iata": "ATH"})


def test_cancelled_flights_are_not_counted_as_flown(bundle):
    assert bundle["totals"]["flights"] == 6
    assert bundle["totals"]["cancelled"] == 1


def test_continents_are_counted_correctly(bundle):
    """Under the old timezone logic JFK and ATH shared no continent name."""
    assert bundle["totals"]["continents"] == 2
    assert bundle["totals"]["continent_names"] == ["Europe", "North America"]


def test_countries_and_airports(bundle):
    assert bundle["totals"]["countries"] == 3      # GR, IT, US
    assert set(bundle["totals"]["country_codes"]) == {"GR", "IT", "US"}
    assert bundle["totals"]["airports"] == 4       # ATH, FCO, JFK, SKG


def test_domestic_split(bundle):
    assert bundle["totals"]["domestic"] == 1       # ATH-SKG
    assert bundle["totals"]["international"] == 5


def test_earth_laps_and_moon_fraction(bundle):
    assert 0 < bundle["totals"]["earth_laps"] < 1
    assert 0 < bundle["totals"]["moon_fraction"] < 1


def test_measured_duration_is_preferred_over_the_estimate(bundle):
    assert bundle["totals"]["duration_measured_count"] == 1


def test_delay_statistics(bundle):
    assert bundle["totals"]["delay_reported_count"] == 2
    assert bundle["totals"]["delay_average_minutes"] == pytest.approx(15.0)
    assert bundle["totals"]["on_time_rate"] == pytest.approx(50.0)


def test_most_flown_route_is_direction_agnostic(bundle):
    """ATH-FCO and FCO-ATH are the same route flown four times."""
    assert bundle["records"]["most_flown_route"] == {"name": "ATH ↔ FCO", "count": 4}


def test_longest_and_shortest(bundle):
    assert bundle["records"]["longest"]["label"] == "ATH → JFK"
    assert bundle["records"]["shortest"]["label"] == "ATH → SKG"


def test_furthest_from_home(bundle):
    assert bundle["records"]["furthest_from_home"]["iata"] == "JFK"


def test_highest_and_lowest_airport(bundle):
    """Uses the Alt column the old code loaded and never read."""
    assert bundle["records"]["highest_airport"]["iata"] in {"ATH", "FCO", "SKG", "JFK"}
    assert bundle["records"]["lowest_airport"]["elevation_ft"] <= \
        bundle["records"]["highest_airport"]["elevation_ft"]


def test_latitude_extremes(bundle):
    assert bundle["records"]["northernmost"]["iata"] == "FCO"   # 41.8N
    assert bundle["records"]["southernmost"]["iata"] == "ATH"   # 37.9N


def test_longest_gap(bundle):
    gap = bundle["records"]["longest_gap"]
    assert gap["from"] == "2024-05-09"
    assert gap["to"] == "2026-03-01"
    assert gap["days"] > 600


def test_hemispheres(bundle):
    assert set(bundle["records"]["hemispheres"]) == {"N", "E", "W"}


def test_aircraft_families_consolidate_variants(bundle):
    """A320neo and A321 are two types but one family."""
    families = {item["name"]: item["count"] for item in
                bundle["breakdowns"]["aircraft_families"]}
    assert families["Airbus A320 family"] == 4


def test_manufacturer_split(bundle):
    makers = {item["name"]: item["count"] for item in
              bundle["breakdowns"]["manufacturers"]}
    assert makers["Airbus"] == 5
    assert makers["De Havilland"] == 1


def test_seat_breakdowns(bundle):
    positions = {item["name"]: item["count"] for item in
                 bundle["breakdowns"]["seat_positions"]}
    assert positions["Window"] == 2    # 12A, 2A
    assert positions["Aisle"] == 1     # 12C
    assert positions["Middle"] == 1    # 30B


def test_airport_traffic_splits_departures_and_arrivals(bundle):
    ath = next(a for a in bundle["breakdowns"]["airport_traffic"]
               if a["name"] == "ATH")
    assert ath["departures"] == 4
    assert ath["arrivals"] == 2


def test_repeat_airframes(bundle):
    assert bundle["breakdowns"]["repeat_airframes"] == [{"name": "SX-NEA", "count": 2}]


def test_years_series_includes_empty_years(bundle):
    """The old chart dropped gap years from the axis entirely."""
    years = {item["year"]: item for item in bundle["series"]["years"]}
    assert set(years) == {2024, 2025, 2026}
    assert years[2025]["flights"] == 0
    assert years[2025]["distance_km"] == 0.0
    assert years[2024]["flights"] == 4


def test_new_airports_per_year(bundle):
    years = {item["year"]: item for item in bundle["series"]["years"]}
    assert years[2024]["new_airports"] == 2     # ATH, FCO
    assert years[2026]["new_airports"] == 2     # JFK, SKG


def test_cumulative_distance_is_monotonic(bundle):
    values = [point["distance_km"] for point in
              bundle["series"]["cumulative_distance"]]
    assert values == sorted(values)
    assert values[-1] == pytest.approx(bundle["totals"]["distance_km"], abs=1)


def test_monthly_and_weekday_series_cover_every_slot(bundle):
    assert len(bundle["series"]["months"]) == 12
    assert len(bundle["series"]["weekdays"]) == 7


def test_data_quality_reports_gaps(bundle):
    quality = bundle["data_quality"]
    assert quality["total"] == 7
    assert quality["missing_times"] == 6
    assert quality["missing_registration"] == 5
    assert quality["unresolved"] == []


def test_routing_factor_scales_distance(db):
    flights = enrich_all([build_input(ROUTES[0], db)], db)
    plain = compute(flights, db, {})["totals"]["distance_km"]
    padded = compute(flights, db, {"routing_factor": 1.1})["totals"]["distance_km"]
    assert padded == pytest.approx(plain * 1.1, abs=0.1)


def test_empty_history_is_safe(db):
    bundle = compute([], db, {})
    assert bundle["totals"]["flights"] == 0
    assert bundle["totals"]["distance_km"] == 0
    assert bundle["records"] == {}
    assert bundle["series"]["years"] == []


def test_stats_without_a_home_airport(db):
    flights = enrich_all([build_input(r, db) for r in ROUTES], db)
    bundle = compute(flights, db, {})
    assert bundle["home"] is None
    assert bundle["records"]["furthest_from_home"] is None
