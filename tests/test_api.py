
from tests.conftest import read_history


def test_bootstrap_returns_everything_the_page_needs(client):
    payload = client.get("/api/bootstrap").get_json()
    assert payload["status"] == "success"
    assert payload["flights"] == []
    assert "stats" in payload and "settings" in payload
    assert payload["reference"]["airport_count"] > 6000
    assert "Economy" in payload["reference"]["cabins"]
    assert "Airbus A320neo" in payload["reference"]["aircraft"]
    assert payload["version"]


def test_add_flight(client, history_file):
    response = client.post("/api/flights", json={
        "dep": "ATH", "dest": "FCO", "date": "2025-01-10",
        "flight_no": "A3 680", "airline": "Aegean", "aircraft": "A320neo",
        "seat": "12A", "cabin": "Economy"})
    assert response.status_code == 200
    payload = response.get_json()
    assert len(payload["flights"]) == 1
    flight = payload["flights"][0]
    assert flight["flight_no"] == "A3680"
    assert flight["label"] == "ATH → FCO"
    assert flight["seat_position"] == "Window"
    assert flight["co2_kg"] > 0
    # Only inputs hit the disk.
    assert "distance_km" not in read_history(history_file)[0]


def test_add_flight_rejects_bad_airport(client):
    response = client.post("/api/flights", json={"dep": "ZZZ", "dest": "FCO"})
    assert response.status_code == 400
    assert "ZZZ" in response.get_json()["message"]


def test_duplicate_add_asks_for_confirmation(seeded):
    duplicate = {"dep": "ATH", "dest": "FCO", "date": "2025-03-01",
                 "flight_no": "A3680"}
    response = seeded.post("/api/flights", json=duplicate)
    assert response.status_code == 409
    payload = response.get_json()
    assert payload["needs_confirmation"] is True
    assert payload["duplicate_of"][0]["label"] == "ATH → FCO"

    forced = seeded.post("/api/flights", json={**duplicate, "allow_duplicate": True})
    assert forced.status_code == 200
    assert len(forced.get_json()["flights"]) == 4


def test_edit_flight_keeps_its_position_and_id(seeded):
    flights = seeded.get("/api/history").get_json()["flights"]
    target = flights[1]
    response = seeded.put(f"/api/flights/{target['id']}", json={
        "dep": "FCO", "dest": "ATH", "date": "2025-03-08",
        "flight_no": "A3681", "airline": "Aegean", "aircraft": "A321neo",
        "seat": "1A", "cabin": "Business"})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["flights"][1]["id"] == target["id"]
    assert payload["flights"][1]["aircraft_type"] == "Airbus A321neo"
    assert payload["flights"][1]["cabin"] == "Business"
    # The pre-edit record comes back so the UI can offer an undo.
    assert payload["previous"]["aircraft"] == "A320neo"


def test_edit_missing_flight(client):
    assert client.put("/api/flights/nope", json={"dep": "ATH", "dest": "FCO"}
                      ).status_code == 404


def test_delete_and_restore(seeded):
    flights = seeded.get("/api/history").get_json()["flights"]
    target = flights[0]
    deleted = seeded.delete(f"/api/flights/{target['id']}")
    assert deleted.status_code == 200
    payload = deleted.get_json()
    assert len(payload["flights"]) == 2
    removed = payload["removed"]

    restored = seeded.post("/api/flights/restore", json={"flight": removed})
    assert restored.status_code == 200
    assert len(restored.get_json()["flights"]) == 3
    assert any(f["id"] == target["id"]
               for f in restored.get_json()["flights"])


def test_restore_validates_its_input(client):
    """Undo used to append whatever JSON the client sent, unchecked."""
    response = client.post("/api/flights/restore",
                           json={"flight": {"dep_iata": "ZZZ", "dest_iata": "FCO"}})
    assert response.status_code == 400


def test_delete_missing_flight(client):
    assert client.delete("/api/flights/nope").status_code == 404


def test_concurrent_edit_is_rejected_with_409(seeded):
    stale = seeded.get("/api/history").get_json()["version"]
    seeded.post("/api/flights", json={"dep": "ATH", "dest": "VIE",
                                      "date": "2025-07-01"})
    response = seeded.post(
        "/api/flights", json={"dep": "ATH", "dest": "MLA", "date": "2025-08-01"},
        headers={"X-History-Version": stale})
    assert response.status_code == 409
    assert "another tab" in response.get_json()["message"]


def test_matching_version_header_is_accepted(seeded):
    current = seeded.get("/api/history").get_json()["version"]
    response = seeded.post(
        "/api/flights", json={"dep": "ATH", "dest": "VIE", "date": "2025-07-01"},
        headers={"X-History-Version": current})
    assert response.status_code == 200


def test_stats_endpoint(seeded):
    stats = seeded.get("/api/stats").get_json()
    assert stats["totals"]["flights"] == 3
    assert stats["totals"]["continents"] == 2        # Europe + North America
    assert stats["records"]["longest"]["label"] == "ATH → JFK"


def test_airport_search_endpoint(client):
    results = client.get("/api/airports/search?q=athe").get_json()
    assert results[0]["iata"] == "ATH"
    assert results[0]["tz_name"] == "Europe/Athens"
    assert client.get("/api/airports/search?q=a").get_json() == []


def test_airport_detail_endpoint(client):
    airport = client.get("/api/airports/LPB").get_json()
    assert airport["elevation_ft"] > 13000
    assert client.get("/api/airports/ZZZZ").status_code == 404


def test_aircraft_resolve_endpoint(client):
    assert client.get("/api/aircraft/resolve?q=738").get_json()["canonical"] == \
        "Boeing 737-800"
    assert client.get("/api/aircraft/resolve?q=Concorde").get_json()["canonical"] == ""


def test_settings_round_trip(client):
    assert client.get("/api/settings").get_json()["units"] == "km"
    response = client.post("/api/settings", json={
        "home_iata": "ath", "units": "mi", "globe_texture": "night",
        "arc_color_mode": "haul", "routing_factor": 1.05})
    assert response.status_code == 200
    settings = response.get_json()["settings"]
    assert settings["home_iata"] == "ATH"
    assert settings["units"] == "mi"
    assert settings["globe_texture"] == "night"
    assert settings["routing_factor"] == 1.05


def test_settings_reject_unknown_home_airport(client):
    assert client.post("/api/settings", json={"home_iata": "ZZZ"}
                       ).status_code == 400


def test_settings_ignore_invalid_values(client):
    settings = client.post("/api/settings", json={
        "units": "furlongs", "globe_texture": "plaid",
        "routing_factor": 99}).get_json()["settings"]
    assert settings["units"] == "km"
    assert settings["globe_texture"] == "blue-marble"
    assert settings["routing_factor"] == 1.25      # clamped


def test_home_airport_unlocks_distance_from_home(seeded):
    seeded.post("/api/settings", json={"home_iata": "ATH"})
    stats = seeded.get("/api/stats").get_json()
    assert stats["home"]["iata"] == "ATH"
    assert stats["records"]["furthest_from_home"]["iata"] == "JFK"


def test_import_endpoint_reports_per_row(client):
    response = client.post("/api/flights/import", json={"csv":
        "flight_no,date,dep,dest\n"
        "A3680,2025-01-10,ATH,FCO\n"
        "BAD,2025-01-11,ZZZ,FCO\n"})
    assert response.status_code == 200
    report = response.get_json()["report"]
    assert report["added"] == 1
    assert report["failed"] == 1
    assert "ZZZ" in report["rows"][1]["reason"]


def test_import_rejects_non_json(client):
    assert client.post("/api/flights/import", data="nope",
                       content_type="text/plain").status_code == 400


def test_export_endpoints(seeded):
    for fmt, needle in (("json", "flight-tracker-export"),
                        ("csv", "flight_no,date"),
                        ("gpx", "<gpx"),
                        ("kml", "<kml")):
        response = seeded.get(f"/api/export?format={fmt}")
        assert response.status_code == 200
        assert needle in response.get_data(as_text=True)
        assert "attachment" in response.headers["Content-Disposition"]


def test_export_rejects_unknown_format(client):
    assert client.get("/api/export?format=pdf").status_code == 400


def test_countries_endpoint_degrades_without_the_dataset(client):
    """Offline with no cache, the choropleth is skipped, not fatal."""
    payload = client.get("/api/countries").get_json()
    assert payload["type"] == "FeatureCollection"


def test_index_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"<title>" in response.data


def test_unknown_api_endpoint_returns_json_404(client):
    response = client.get("/api/nonsense")
    assert response.status_code == 404
    assert response.get_json()["status"] == "error"


def test_legacy_endpoints_still_work(seeded):
    flights = seeded.get("/get_history").get_json()
    assert len(flights) == 3
    results = seeded.get("/search_airport?q=athe").get_json()
    assert results[0]["iata"] == "ATH"
