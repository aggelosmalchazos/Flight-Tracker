"""Paths and runtime configuration, all overridable by environment variable."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _path(env, *parts):
    return os.environ.get(env) or os.path.join(BASE_DIR, *parts)


DATA_DIR = os.environ.get("FLIGHT_TRACKER_DATA") or os.path.join(BASE_DIR, "data")
HISTORY_FILE = _path("FLIGHT_TRACKER_HISTORY", "flight_history.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
AIRPORTS_FILE = os.path.join(DATA_DIR, "airports.dat")
COUNTRIES_FILE = os.path.join(DATA_DIR, "countries.geojson")

HOST = os.environ.get("FLIGHT_TRACKER_HOST", "127.0.0.1")
PORT = int(os.environ.get("FLIGHT_TRACKER_PORT", "5000"))
DEBUG = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
