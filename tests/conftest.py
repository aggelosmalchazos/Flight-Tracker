import json
import os
import sys

import pytest

# Tests never reach the network: they run against the checked-in caches.
os.environ.setdefault("FLIGHT_TRACKER_OFFLINE", "1")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flight_tracker.airports import load as load_airports  # noqa: E402
from flight_tracker.app import create_app  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AIRPORTS = os.path.join(REPO, "data", "airports.dat")


@pytest.fixture(scope="session")
def db():
    return load_airports(AIRPORTS)


@pytest.fixture
def history_file(tmp_path):
    return str(tmp_path / "flight_history.json")


@pytest.fixture
def client(tmp_path, history_file):
    app = create_app(history_file=history_file, airports_file=AIRPORTS,
                     settings_file=str(tmp_path / "settings.json"),
                     countries_file=str(tmp_path / "countries.geojson"))
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


@pytest.fixture
def seeded(client, history_file):
    """A client with three flights already recorded."""
    for flight in (
        {"dep": "ATH", "dest": "FCO", "date": "2025-03-01", "flight_no": "A3 680",
         "airline": "Aegean", "aircraft": "A320neo", "seat": "12A",
         "cabin": "Economy", "dep_time": "07:10", "arr_time": "08:20"},
        {"dep": "FCO", "dest": "ATH", "date": "2025-03-08", "flight_no": "A3681",
         "airline": "Aegean", "aircraft": "A320neo", "seat": "3C"},
        {"dep": "ATH", "dest": "JFK", "date": "2025-06-10", "flight_no": "A3 990",
         "airline": "Aegean", "aircraft": "A350-900", "seat": "30K",
         "cabin": "Business", "dep_time": "11:45", "arr_time": "16:05"},
    ):
        response = client.post("/api/flights", json=flight)
        assert response.status_code == 200, response.get_json()
    return client


def read_history(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
