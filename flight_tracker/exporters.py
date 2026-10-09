"""Export a history to JSON, CSV, GPX or KML.

Export used to be JSON only, written in the browser from whatever the page
happened to be holding. GPX and KML open in Google Earth, GPS software and
most mapping tools; CSV opens in a spreadsheet.
"""
import csv
import io
import json
from xml.sax.saxutils import escape

from .flights import INPUT_FIELDS
from .geo import great_circle_km

#: Columns for the CSV export. The leading block is exactly what the CSV
#: importer accepts, so an export round-trips.
CSV_COLUMNS = (
    "flight_no", "date", "dep_iata", "dest_iata", "dep_time", "arr_time",
    "arr_date", "airline", "aircraft", "registration", "seat", "cabin",
    "booking_class", "status", "delay_minutes", "purpose", "notes",
    # Derived, for convenience in a spreadsheet; ignored on import.
    "distance_km", "duration_hours", "duration_measured", "co2_kg",
    "dep_name", "dep_city", "dep_country", "dep_continent",
    "dest_name", "dest_city", "dest_country", "dest_continent",
    "domestic", "haul", "aircraft_type", "aircraft_family",
    "seat_position", "seat_side", "seat_section",
    "timezone_shift_hours", "overnight", "red_eye",
)

MIME = {
    "json": "application/json",
    "csv": "text/csv",
    "gpx": "application/gpx+xml",
    "kml": "application/vnd.google-earth.kml+xml",
}


def to_json(flights):
    """Full enriched export. Re-importing reads only the input fields."""
    return json.dumps({
        "format": "flight-tracker-export",
        "version": 2,
        "input_fields": list(INPUT_FIELDS),
        "flights": flights,
    }, indent=2, ensure_ascii=False)


def to_csv(flights):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(CSV_COLUMNS),
                            extrasaction="ignore")
    writer.writeheader()
    for flight in flights:
        writer.writerow({key: flight.get(key, "") for key in CSV_COLUMNS})
    return buffer.getvalue()


def _great_circle_points(start, end, steps=48):
    """Interpolate along the great circle so the track draws as a curve."""
    import math
    lat1, lng1 = math.radians(start[0]), math.radians(start[1])
    lat2, lng2 = math.radians(end[0]), math.radians(end[1])
    d = great_circle_km(start, end) / 6371.009
    if d == 0:
        return [start, end]
    points = []
    for step in range(steps + 1):
        f = step / steps
        a = math.sin((1 - f) * d) / math.sin(d)
        b = math.sin(f * d) / math.sin(d)
        x = a * math.cos(lat1) * math.cos(lng1) + b * math.cos(lat2) * math.cos(lng2)
        y = a * math.cos(lat1) * math.sin(lng1) + b * math.cos(lat2) * math.sin(lng2)
        z = a * math.sin(lat1) + b * math.sin(lat2)
        points.append((math.degrees(math.atan2(z, math.sqrt(x * x + y * y))),
                       math.degrees(math.atan2(y, x))))
    return points


def _drawable(flights):
    return [f for f in flights if f.get("resolved")]


def to_gpx(flights):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="Flight Tracker" '
           'xmlns="http://www.topografix.com/GPX/1/1">',
           '  <metadata><name>Flight history</name></metadata>']
    seen = {}
    for flight in _drawable(flights):
        for side, lat_key, lng_key in (("dep", "startLat", "startLng"),
                                       ("dest", "endLat", "endLng")):
            code = flight.get(f"{side}_iata")
            if code and code not in seen:
                seen[code] = (flight[lat_key], flight[lng_key],
                              flight.get(f"{side}_name", code))
    for code, (lat, lng, name) in sorted(seen.items()):
        out.append(f'  <wpt lat="{lat:.6f}" lon="{lng:.6f}">'
                   f'<name>{escape(code)}</name>'
                   f'<desc>{escape(name)}</desc></wpt>')
    for flight in _drawable(flights):
        label = escape(f"{flight.get('flight_no') or flight.get('label', '')} "
                       f"{flight.get('date', '')}".strip())
        out.append(f'  <trk><name>{label}</name><trkseg>')
        for lat, lng in _great_circle_points(
                (flight["startLat"], flight["startLng"]),
                (flight["endLat"], flight["endLng"])):
            out.append(f'    <trkpt lat="{lat:.6f}" lon="{lng:.6f}"/>')
        out.append('  </trkseg></trk>')
    out.append('</gpx>')
    return "\n".join(out)


def to_kml(flights):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
           '  <name>Flight history</name>',
           '  <Style id="route"><LineStyle><color>ffffe100</color>'
           '<width>2</width></LineStyle></Style>',
           '  <Style id="airport"><IconStyle><color>ffffffff</color>'
           '<scale>0.9</scale></IconStyle></Style>',
           '  <Folder><name>Airports</name>']
    seen = {}
    for flight in _drawable(flights):
        for side, lat_key, lng_key in (("dep", "startLat", "startLng"),
                                       ("dest", "endLat", "endLng")):
            code = flight.get(f"{side}_iata")
            if code and code not in seen:
                seen[code] = (flight[lat_key], flight[lng_key],
                              flight.get(f"{side}_name", code))
    for code, (lat, lng, name) in sorted(seen.items()):
        out.append(f'    <Placemark><name>{escape(code)}</name>'
                   f'<description>{escape(name)}</description>'
                   f'<styleUrl>#airport</styleUrl>'
                   f'<Point><coordinates>{lng:.6f},{lat:.6f},0</coordinates>'
                   f'</Point></Placemark>')
    out.append('  </Folder>')
    out.append('  <Folder><name>Flights</name>')
    for flight in _drawable(flights):
        name = escape(flight.get("flight_no") or flight.get("label", ""))
        detail = escape(
            f"{flight.get('label', '')} · {flight.get('date', '')} · "
            f"{round(flight.get('distance_km', 0)):,} km · "
            f"{flight.get('airline', '')} {flight.get('aircraft_type', '')}".strip())
        coords = " ".join(
            f"{lng:.6f},{lat:.6f},{int(30000 * (1 - abs(2 * i / 48 - 1))):d}"
            for i, (lat, lng) in enumerate(_great_circle_points(
                (flight["startLat"], flight["startLng"]),
                (flight["endLat"], flight["endLng"]))))
        out.append(f'    <Placemark><name>{name}</name>'
                   f'<description>{detail}</description>'
                   f'<styleUrl>#route</styleUrl>'
                   f'<LineString><tessellate>1</tessellate>'
                   f'<altitudeMode>absolute</altitudeMode>'
                   f'<coordinates>{coords}</coordinates></LineString></Placemark>')
    out.append('  </Folder>')
    out.append('</Document></kml>')
    return "\n".join(out)


def export(flights, fmt):
    """Render flights in the requested format. Returns (body, mimetype)."""
    fmt = (fmt or "json").lower()
    if fmt == "json":
        return to_json(flights), MIME["json"]
    if fmt == "csv":
        return to_csv(flights), MIME["csv"]
    if fmt == "gpx":
        return to_gpx(flights), MIME["gpx"]
    if fmt == "kml":
        return to_kml(flights), MIME["kml"]
    raise ValueError(f"Unsupported export format: {fmt}")
