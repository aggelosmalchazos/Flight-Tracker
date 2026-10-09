import json
import xml.etree.ElementTree as ET

import pytest

from flight_tracker import exporters, importer
from flight_tracker.flights import build_input, enrich_all


def test_csv_import_with_friendly_headers(db):
    csv_text = ("Flight,Date,From,To,Carrier,Type,Tail,Seat,Class\n"
                "A3680,2025-01-10,ATH,FCO,Aegean,A320neo,SX-NEA,12A,Economy\n"
                "FR645,2025-01-12,FCO,ATH,Ryanair,738,EI-EFE,03E,Economy\n")
    records, report = importer.run({"csv": csv_text}, [], db)
    assert report["added"] == 2
    assert report["failed"] == 0
    assert records[0]["dep_iata"] == "ATH"
    assert records[0]["airline"] == "Aegean"
    assert records[1]["registration"] == "EI-EFE"


def test_csv_import_accepts_semicolons(db):
    csv_text = "flight_no;date;dep;dest\nA3680;2025-01-10;ATH;FCO\n"
    _, report = importer.run({"csv": csv_text}, [], db)
    assert report["added"] == 1


def test_import_reports_each_failed_row(db):
    """The old importer collapsed every failure into one 'skipped' count."""
    csv_text = ("flight_no,date,dep,dest\n"
                "A3680,2025-01-10,ATH,FCO\n"
                "XX1,2025-01-11,ZZZ,FCO\n"
                "XX2,2025-01-12,ATH,ATH\n")
    _, report = importer.run({"csv": csv_text}, [], db)
    assert report["added"] == 1
    assert report["failed"] == 2
    failures = [row for row in report["rows"] if row["status"] == "failed"]
    assert "ZZZ" in failures[0]["reason"]
    assert "same airport" in failures[1]["reason"]
    assert all(row["row"] for row in report["rows"])


def test_import_recomputes_distance_rather_than_trusting_the_file(db):
    """A payload claiming a 12,000 km ATH-FCO used to be stored verbatim."""
    payload = [{"dep_iata": "ATH", "dest_iata": "FCO", "date": "2025-01-10",
                "distance_km": 12000, "startLat": 0, "startLng": 0,
                "endLat": 0, "endLng": 0}]
    records, report = importer.run(payload, [], db)
    assert report["added"] == 1
    flight = enrich_all(records, db)[0]
    assert flight["distance_km"] == pytest.approx(1086.3, abs=1)


def test_import_skips_duplicates(db):
    existing = [build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-10",
                             "flight_no": "A3680"}, db)]
    csv_text = ("flight_no,date,dep,dest\n"
                "A3 680,2025-01-10,ATH,FCO\n"
                "A3681,2025-01-11,FCO,ATH\n")
    _, report = importer.run(csv_text and {"csv": csv_text}, existing, db)
    assert report["added"] == 1
    assert report["skipped"] == 1


def test_import_can_allow_duplicates(db):
    existing = [build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-10",
                             "flight_no": "A3680"}, db)]
    csv_text = "flight_no,date,dep,dest\nA3680,2025-01-10,ATH,FCO\n"
    _, report = importer.run({"csv": csv_text}, existing, db,
                             skip_duplicates=False)
    assert report["added"] == 1


def test_import_rejects_unknown_payload(db):
    with pytest.raises(ValueError, match="Unrecognised"):
        importer.run("just a string", [], db)
    with pytest.raises(ValueError):
        importer.run({"nothing": "useful"}, [], db)


def test_export_round_trips_through_json(db):
    records = [build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-10",
                            "flight_no": "A3680", "seat": "12A",
                            "cabin": "Economy", "aircraft": "A320neo"}, db)]
    flights = enrich_all(records, db)
    body, _ = exporters.export(flights, "json")
    reimported, report = importer.run(json.loads(body), [], db)
    assert report["added"] == 1
    assert reimported[0]["flight_no"] == "A3680"
    assert reimported[0]["seat"] == "12A"
    assert enrich_all(reimported, db)[0]["distance_km"] == \
        pytest.approx(flights[0]["distance_km"])


def test_export_round_trips_through_csv(db):
    records = [build_input({"dep": "ATH", "dest": "JFK", "date": "2025-06-10",
                            "flight_no": "A3990", "dep_time": "11:45",
                            "arr_time": "16:05", "cabin": "Business"}, db)]
    flights = enrich_all(records, db)
    body, _ = exporters.export(flights, "csv")
    reimported, report = importer.run({"csv": body}, [], db)
    assert report["added"] == 1
    assert reimported[0]["dep_time"] == "11:45"
    assert reimported[0]["cabin"] == "Business"


def test_reimporting_an_export_does_not_duplicate(db):
    records = [build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-10",
                            "flight_no": "A3680"}, db)]
    body, _ = exporters.export(enrich_all(records, db), "json")
    _, report = importer.run(json.loads(body), records, db)
    assert report["added"] == 0
    assert report["skipped"] == 1


@pytest.mark.parametrize("fmt", ["json", "csv", "gpx", "kml"])
def test_every_export_format_produces_output(db, fmt):
    flights = enrich_all([build_input(
        {"dep": "LAX", "dest": "NRT", "date": "2025-06-10"}, db)], db)
    body, mimetype = exporters.export(flights, fmt)
    assert body and mimetype


@pytest.mark.parametrize("fmt", ["gpx", "kml"])
def test_geo_exports_are_valid_xml(db, fmt):
    flights = enrich_all([
        build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-10"}, db),
        build_input({"dep": "LAX", "dest": "NRT", "date": "2025-06-10"}, db),
    ], db)
    body, _ = exporters.export(flights, fmt)
    root = ET.fromstring(body)
    assert root is not None


def test_gpx_includes_a_waypoint_per_airport(db):
    flights = enrich_all([
        build_input({"dep": "ATH", "dest": "FCO", "date": "2025-01-10"}, db),
        build_input({"dep": "FCO", "dest": "ATH", "date": "2025-01-12"}, db),
    ], db)
    body, _ = exporters.export(flights, "gpx")
    assert body.count("<wpt") == 2        # ATH and FCO, not four
    assert body.count("<trk>") == 2


def test_kml_escapes_special_characters(db):
    flights = enrich_all([build_input(
        {"dep": "ATH", "dest": "FCO", "date": "2025-01-10",
         "airline": "Fish & Chips Air"}, db)], db)
    body, _ = exporters.export(flights, "kml")
    assert "Fish &amp; Chips Air" in body
    ET.fromstring(body)


def test_export_rejects_unknown_format(db):
    with pytest.raises(ValueError, match="Unsupported"):
        exporters.export([], "pdf")


def test_unresolved_flights_are_skipped_in_geo_exports(db):
    flights = enrich_all([{"id": "x", "dep_iata": "ZZZ", "dest_iata": "ATH"}], db)
    body, _ = exporters.export(flights, "gpx")
    ET.fromstring(body)
    assert "<trk>" not in body
