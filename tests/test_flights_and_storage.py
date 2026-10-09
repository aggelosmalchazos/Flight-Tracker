import json
import os

import pytest

from flight_tracker.flights import (
    FlightError,
    build_input,
    enrich,
    find_duplicates,
    normalize_flight_no,
)
from flight_tracker.storage import ConcurrentModification, Store, migrate_record


def test_normalize_flight_no():
    """The real history contained 'A3 682 ' with an interior and trailing space."""
    assert normalize_flight_no("A3 682 ") == "A3682"
    assert normalize_flight_no("  fr 645") == "FR645"
    assert normalize_flight_no("") == ""
    assert normalize_flight_no(None) == ""


def test_build_input_rejects_unknown_airports(db):
    with pytest.raises(FlightError, match="ZZZ"):
        build_input({"dep": "ZZZ", "dest": "ATH"}, db)
    with pytest.raises(FlightError, match=r"\(empty\)"):
        build_input({"dep": "", "dest": "ATH"}, db)


def test_build_input_rejects_same_airport(db):
    with pytest.raises(FlightError, match="same airport"):
        build_input({"dep": "ATH", "dest": "ATH"}, db)


def test_build_input_rejects_bad_date(db):
    with pytest.raises(FlightError, match="date"):
        build_input({"dep": "ATH", "dest": "FCO", "date": "18/08/2017"}, db)


def test_build_input_rejects_bad_status_and_purpose(db):
    with pytest.raises(FlightError, match="status"):
        build_input({"dep": "ATH", "dest": "FCO", "status": "maybe"}, db)
    with pytest.raises(FlightError, match="purpose"):
        build_input({"dep": "ATH", "dest": "FCO", "purpose": "smuggling"}, db)


def test_build_input_normalises(db):
    record = build_input({"dep": "ath", "dest": " fco ", "flight_no": "a3 680",
                          "reg": "sx-nea", "seat": "12a", "cabin": "economy",
                          "registration": "", "booking_class": "y"}, db)
    assert record["dep_iata"] == "ATH"
    assert record["dest_iata"] == "FCO"
    assert record["flight_no"] == "A3680"
    assert record["registration"] == "SX-NEA"
    assert record["seat"] == "12A"
    assert record["cabin"] == "Economy"
    assert record["booking_class"] == "Y"


def test_placeholder_registration_becomes_empty(db):
    """The old data used '-' to mean 'unknown', which polluted counts."""
    assert build_input({"dep": "ATH", "dest": "FCO", "reg": "-"}, db)["registration"] == ""


def test_build_input_stores_only_inputs(db):
    record = build_input({"dep": "ATH", "dest": "FCO"}, db)
    assert "distance_km" not in record
    assert "dep_country" not in record
    assert "startLat" not in record


def test_enrich_derives_everything(db):
    record = build_input({"dep": "ATH", "dest": "JFK", "date": "2025-06-10",
                          "aircraft": "A350-900", "seat": "30K",
                          "cabin": "Business"}, db)
    flight = enrich(record, db)
    assert flight["distance_km"] == pytest.approx(7932.5, abs=1)
    assert flight["dep_continent"] == "Europe"
    assert flight["dest_continent"] == "North America"
    assert flight["dep_country_iso"] == "GR"
    assert flight["domestic"] is False
    assert flight["haul"] == "long-haul"
    assert flight["co2_kg"] > 0
    assert flight["aircraft_family"] == "Airbus A350"
    assert flight["seat_position"] == "Window"
    assert flight["label"] == "ATH → JFK"
    assert flight["dep_icao"] == "LGAV"
    assert flight["dep_elevation_ft"] == 308
    assert flight["resolved"] is True


def test_enrich_detects_domestic(db):
    flight = enrich(build_input({"dep": "ATH", "dest": "SKG"}, db), db)
    assert flight["domestic"] is True
    assert flight["haul"] == "domestic"


def test_enrich_survives_an_unknown_airport(db):
    """A record whose code no longer resolves stays visible, not silently lost."""
    flight = enrich({"id": "x", "dep_iata": "ZZZ", "dest_iata": "ATH"}, db)
    assert flight["resolved"] is False
    assert flight["distance_km"] == 0.0
    assert "unresolved_reason" in flight


def test_frozen_coordinates_keep_a_flight_on_the_globe(db):
    flight = enrich({"id": "x", "dep_iata": "ZZZ", "dest_iata": "ATH",
                     "dep_lat_override": 10.0, "dep_lng_override": 20.0}, db)
    assert flight["resolved"] is True
    assert flight["startLat"] == 10.0


def test_duplicate_detection(db):
    first = build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-01",
                         "flight_no": "A3680"}, db)
    same = build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-01",
                        "flight_no": "A3 680"}, db)
    other_day = build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-02",
                             "flight_no": "A3680"}, db)
    assert find_duplicates(same, [first])
    assert not find_duplicates(other_day, [first])
    # A record never duplicates itself.
    assert not find_duplicates(first, [first])


def test_duplicate_detection_needs_a_date(db):
    undated = build_input({"dep": "ATH", "dest": "FCO"}, db)
    assert find_duplicates(undated, [undated]) == []


# --- storage ------------------------------------------------------------

def test_save_and_load_round_trip(history_file, db):
    store = Store(history_file)
    record = build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-01",
                          "seat": "12A"}, db)
    store.save([record])
    loaded = store.load()
    assert len(loaded) == 1
    assert loaded[0]["dep_iata"] == "ATH"
    assert loaded[0]["seat"] == "12A"


def test_save_only_persists_inputs(history_file, db):
    store = Store(history_file)
    flight = enrich(build_input({"dep": "ATH", "dest": "FCO"}, db), db)
    store.save([flight])
    with open(history_file, encoding="utf-8") as handle:
        stored = json.load(handle)
    assert "distance_km" not in stored[0]
    assert "dep_country" not in stored[0]


def test_save_rotates_a_backup(history_file, db):
    store = Store(history_file)
    store.save([build_input({"dep": "ATH", "dest": "FCO"}, db)])
    store.save([build_input({"dep": "ATH", "dest": "BCN"}, db)])
    assert os.path.exists(history_file + ".bak.1")
    with open(history_file + ".bak.1", encoding="utf-8") as handle:
        assert json.load(handle)[0]["dest_iata"] == "FCO"


def test_concurrent_modification_is_refused(history_file, db):
    """Two tabs each appending used to silently drop one flight."""
    store = Store(history_file)
    store.save([build_input({"dep": "ATH", "dest": "FCO"}, db)])
    stale = store.version()
    store.save([build_input({"dep": "ATH", "dest": "BCN"}, db)])  # another tab
    with pytest.raises(ConcurrentModification):
        store.save([build_input({"dep": "ATH", "dest": "VIE"}, db)],
                   expected_version=stale)


def test_matching_version_is_accepted(history_file, db):
    store = Store(history_file)
    store.save([build_input({"dep": "ATH", "dest": "FCO"}, db)])
    store.save([build_input({"dep": "ATH", "dest": "BCN"}, db)],
               expected_version=store.version())
    assert store.load()[0]["dest_iata"] == "BCN"


def test_missing_file_loads_as_empty(tmp_path):
    assert Store(str(tmp_path / "nope.json")).load() == []


def test_corrupt_file_is_preserved_not_overwritten(history_file):
    with open(history_file, "w", encoding="utf-8") as handle:
        handle.write("{ this is not json")
    store = Store(history_file)
    assert store.load() == []
    assert os.path.exists(history_file + ".corrupt")


def test_migration_strips_derived_fields_and_keeps_inputs():
    legacy = {
        "flight_no": "A3 682 ", "date": "2019-11-27", "aircraft": "Airbus A321",
        "registration": "-", "airline": "Aegean", "id": "abc",
        "startLat": 37.9, "startLng": 23.9, "endLat": 44.5, "endLng": 11.2,
        "dep_iata": "ATH", "dest_iata": "BLQ", "label": "ATH → BLQ",
        "distance_km": 1285.4, "dep_name": "Eleftherios Venizelos",
        "dep_country": "Greece", "dep_continent": "Europe",
    }
    record = migrate_record(legacy)
    assert record["id"] == "abc"
    assert record["dep_iata"] == "ATH"
    assert record["registration"] == ""
    assert "distance_km" not in record
    assert "dep_continent" not in record
    assert "startLat" not in record
    assert record["status"] == "completed"


def test_migration_normalises_legacy_values():
    """Stored "A3 682 " must group with "A3682", not stay a separate key."""
    record = migrate_record({
        "dep_iata": "ath", "dest_iata": "blq", "flight_no": "A3 682 ",
        "seat": "12a", "registration": "sx-nea", "cabin": "economy",
        "booking_class": "y", "purpose": "Leisure",
    })
    assert record["flight_no"] == "A3682"
    assert record["seat"] == "12A"
    assert record["registration"] == "SX-NEA"
    assert record["cabin"] == "Economy"
    assert record["booking_class"] == "Y"
    assert record["purpose"] == "leisure"


def test_migration_of_the_oldest_schema():
    """The very first schema stored distance as the string '1904.5 km'."""
    record = migrate_record({"dep_iata": "ATH", "dest_iata": "BCN",
                             "distance": "1904.5 km", "reg": "SX-NEA"})
    assert "distance" not in record
    assert record["registration"] == "SX-NEA"
