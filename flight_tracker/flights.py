"""The flight record: what gets stored, and what gets derived.

The file on disk holds *inputs only* -- what you actually typed, plus a stable
id. Everything else (coordinates, country, continent, distance, duration,
carbon, seat position, canonical aircraft) is derived when the record is read.

The old schema stored derived values alongside the inputs, which is why fixing
the continent logic previously needed a migration pass over every record. With
derivation on read, correcting the country table or the carbon factors fixes
all history at once, and the file stays small and human-editable.

Airports that no longer resolve are the one exception: a record may carry
frozen `*_override` coordinates so a renamed or removed IATA code does not
silently drop a flight off the globe.
"""
import uuid

from . import aircraft as aircraft_catalogue
from . import estimates, timeutil
from .geo import (
    crosses_antimeridian,
    crosses_equator,
    great_circle_km,
    initial_bearing,
    midpoint,
)

#: Fields persisted to flight_history.json.
INPUT_FIELDS = (
    "id", "flight_no", "date", "dep_iata", "dest_iata",
    "dep_time", "arr_time", "arr_date",
    "airline", "aircraft", "registration", "seat", "cabin", "booking_class",
    "status", "delay_minutes", "purpose", "notes",
)

#: Fields that are numeric-or-absent; every other input field defaults to "".
NUMERIC_FIELDS = ("delay_minutes",)

STATUSES = ("completed", "cancelled", "diverted")
PURPOSES = ("", "leisure", "business", "family", "commuting", "other")
CABINS = ("Economy", "Premium Economy", "Business", "First")


class FlightError(ValueError):
    """Raised when a record cannot be built from the given input."""


def _text(value):
    return str(value or "").strip()


def normalize_flight_no(value):
    """Uppercase and strip all whitespace from a flight number.

    The existing history contained "A3 682 " -- an interior space and a
    trailing one -- which made it a different key from "A3682" everywhere
    flights were grouped by number.
    """
    return "".join(_text(value).split()).upper()


def normalize_cabin(value):
    value = _text(value)
    for cabin in CABINS:
        if value.lower() == cabin.lower():
            return cabin
    return value


def _int_or_none(value):
    try:
        if value in (None, ""):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def build_input(data, db):
    """Validate raw input into a storable record. Raises FlightError."""
    dep_code = _text(data.get("dep") or data.get("dep_iata")).upper()
    dest_code = _text(data.get("dest") or data.get("dest_iata")).upper()

    dep = db.get(dep_code)
    dest = db.get(dest_code)
    missing = [code or "(empty)" for code, found in
               ((dep_code, dep), (dest_code, dest)) if found is None]
    if missing:
        raise FlightError("Airport code not found: " + ", ".join(missing))
    if dep.iata == dest.iata:
        raise FlightError("Departure and destination are the same airport")

    date = _text(data.get("date"))
    if date and timeutil.parse_date(date) is None:
        raise FlightError(f"Could not read the date {date!r} (expected YYYY-MM-DD)")

    status = _text(data.get("status")).lower() or "completed"
    if status not in STATUSES:
        raise FlightError(f"Unknown status {status!r}; expected one of "
                          f"{', '.join(STATUSES)}")

    purpose = _text(data.get("purpose")).lower()
    if purpose not in PURPOSES:
        raise FlightError(f"Unknown purpose {purpose!r}; expected one of "
                          f"{', '.join(p for p in PURPOSES if p)}")

    record = {
        "id": _text(data.get("id")) or uuid.uuid4().hex,
        "flight_no": normalize_flight_no(data.get("flight_no")),
        "date": date,
        "dep_iata": dep.iata,
        "dest_iata": dest.iata,
        "dep_time": timeutil.format_time(timeutil.parse_time(data.get("dep_time"))),
        "arr_time": timeutil.format_time(timeutil.parse_time(data.get("arr_time"))),
        "arr_date": _text(data.get("arr_date")),
        "airline": _text(data.get("airline")),
        "aircraft": _text(data.get("aircraft")),
        "registration": _text(data.get("registration") or data.get("reg")).upper(),
        "seat": _text(data.get("seat")).upper(),
        "cabin": normalize_cabin(data.get("cabin")),
        "booking_class": _text(data.get("booking_class")).upper()[:2],
        "status": status,
        "delay_minutes": _int_or_none(data.get("delay_minutes")),
        "purpose": purpose,
        "notes": _text(data.get("notes")),
    }
    # "-" was used as a placeholder for "unknown registration" in the old
    # data; an empty string says the same thing without polluting counts.
    if record["registration"] in ("-", "N/A", "UNKNOWN"):
        record["registration"] = ""

    for side in ("dep", "dest"):
        for key in (f"{side}_lat_override", f"{side}_lng_override"):
            if data.get(key) is not None:
                record[key] = float(data[key])
    return record


def enrich(record, db):
    """Expand a stored record with everything derivable from it."""
    flight = {}
    for key in INPUT_FIELDS:
        value = record.get(key)
        if key in NUMERIC_FIELDS:
            flight[key] = value if isinstance(value, int) else None
        else:
            flight[key] = "" if value is None else value
    flight["id"] = flight["id"] or uuid.uuid4().hex
    flight["status"] = flight["status"] or "completed"

    dep = db.get(record.get("dep_iata"))
    dest = db.get(record.get("dest_iata"))

    start = _coords(record, "dep", dep)
    end = _coords(record, "dest", dest)
    flight["resolved"] = bool(start and end)
    if not (start and end):
        # Keep the record visible in lists even though it cannot be drawn.
        flight.update({"label": f"{record.get('dep_iata', '???')} → "
                                f"{record.get('dest_iata', '???')}",
                       "distance_km": 0.0, "unresolved_reason":
                       "Unknown airport code; the flight is stored but cannot "
                       "be placed on the globe."})
        return flight

    flight["startLat"], flight["startLng"] = start
    flight["endLat"], flight["endLng"] = end
    flight["distance_km"] = round(great_circle_km(start, end), 1)
    flight["label"] = f"{flight['dep_iata']} → {flight['dest_iata']}"
    flight["bearing"] = round(initial_bearing(start, end), 1)
    mid_lat, mid_lng = midpoint(start, end)
    flight["midLat"], flight["midLng"] = round(mid_lat, 4), round(mid_lng, 4)
    flight["crosses_equator"] = crosses_equator(start, end)
    flight["crosses_antimeridian"] = crosses_antimeridian(start, end)

    for side, airport in (("dep", dep), ("dest", dest)):
        if airport is None:
            continue
        flight[f"{side}_icao"] = airport.icao
        flight[f"{side}_name"] = airport.name
        flight[f"{side}_city"] = airport.city
        flight[f"{side}_country"] = airport.country
        flight[f"{side}_country_iso"] = airport.country_iso
        flight[f"{side}_continent"] = airport.continent
        flight[f"{side}_elevation_ft"] = airport.elevation_ft
        flight[f"{side}_tz"] = airport.tz_name

    flight["domestic"] = bool(dep and dest and dep.country_iso
                              and dep.country_iso == dest.country_iso)

    # --- Times ---
    times = timeutil.resolve(
        flight["date"], flight["dep_time"], flight["arr_time"], dep, dest,
        flight["arr_date"], flight["distance_km"])
    flight.update(times)
    if flight["duration_hours"] is None:
        flight["duration_hours"] = round(estimates.block_hours(flight["distance_km"]), 3)
        flight["duration_measured"] = False

    # --- Aircraft ---
    entry = aircraft_catalogue.info(flight["aircraft"])
    flight["aircraft_type"] = entry["canonical"] if entry else flight["aircraft"]
    flight["aircraft_family"] = entry["family"] if entry else ""
    flight["aircraft_manufacturer"] = entry["manufacturer"] if entry else ""
    flight["aircraft_body"] = entry["body"] if entry else ""
    flight["aircraft_recognised"] = bool(entry)

    # --- Seat ---
    seat = aircraft_catalogue.seat_detail(flight["seat"], flight["aircraft"],
                                          flight["cabin"])
    flight["seat_position"] = seat["position"] if seat else ""
    flight["seat_side"] = seat["side"] if seat else ""
    flight["seat_section"] = seat["section"] if seat else ""
    flight["seat_row"] = seat["row"] if seat else None
    flight["seat_approximate"] = seat["approximate"] if seat else False

    # --- Carbon ---
    flight["co2_kg"] = estimates.co2_kg(flight["distance_km"], flight["cabin"],
                                        flight["domestic"])
    flight["haul"] = estimates.haul(flight["distance_km"], flight["domestic"])
    return flight


def _coords(record, side, airport):
    lat = record.get(f"{side}_lat_override")
    lng = record.get(f"{side}_lng_override")
    if lat is not None and lng is not None:
        return float(lat), float(lng)
    if airport is None:
        return None
    return airport.lat, airport.lng


def enrich_all(records, db):
    return [enrich(record, db) for record in records]


def duplicate_key(record):
    """Key identifying the same sector on the same day."""
    return (record.get("date", ""), record.get("dep_iata", ""),
            record.get("dest_iata", ""),
            normalize_flight_no(record.get("flight_no")))


def find_duplicates(record, history):
    """Existing records that look like the same flight."""
    key = duplicate_key(record)
    if not key[0]:
        return []
    return [other for other in history
            if other.get("id") != record.get("id")
            and duplicate_key(other) == key]
