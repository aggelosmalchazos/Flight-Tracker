"""Bulk import, with per-row reporting.

The old importer swallowed every exception into a single `skipped` counter, so
a failed import told you a number and nothing else. Each row now comes back
with its own outcome and reason.
"""
import csv
import io

from .flights import FlightError, build_input, find_duplicates

#: Column aliases accepted in CSV headers, so an export from this app, a
#: hand-written sheet, or a dump from another tracker all load.
_ALIASES = {
    "dep": "dep_iata", "from": "dep_iata", "origin": "dep_iata",
    "departure": "dep_iata", "dep_airport": "dep_iata",
    "dest": "dest_iata", "to": "dest_iata", "destination": "dest_iata",
    "arrival": "dest_iata", "arr_iata": "dest_iata", "dest_airport": "dest_iata",
    "flight": "flight_no", "flight_number": "flight_no", "number": "flight_no",
    "reg": "registration", "tail": "registration", "tail_number": "registration",
    "type": "aircraft", "aircraft_type": "aircraft", "equipment": "aircraft",
    "carrier": "airline", "operator": "airline",
    "class": "cabin", "cabin_class": "cabin",
    "departure_time": "dep_time", "std": "dep_time", "atd": "dep_time",
    "arrival_time": "arr_time", "sta": "arr_time", "ata": "arr_time",
    "arrival_date": "arr_date",
    "comment": "notes", "comments": "notes", "remarks": "notes",
    "delay": "delay_minutes",
}


def _canonical_row(row):
    out = {}
    for key, value in row.items():
        if key is None:
            continue
        clean = str(key).strip().lower().replace(" ", "_").replace("-", "_")
        out[_ALIASES.get(clean, clean)] = value
    return out


def parse_payload(payload):
    """Normalise any accepted import payload into a list of raw rows.

    Accepts a bare JSON array, {"flights": [...]} (this app's export), or
    {"csv": "<text>"}.
    """
    if isinstance(payload, list):
        return [_canonical_row(row) for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        if "csv" in payload:
            text = payload["csv"] or ""
            # Sniff the delimiter so semicolon-separated exports work too.
            try:
                dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(io.StringIO(text), dialect=dialect)
            return [_canonical_row(row) for row in reader]
        if isinstance(payload.get("flights"), list):
            return [_canonical_row(row) for row in payload["flights"]
                    if isinstance(row, dict)]
    raise ValueError("Unrecognised import format. Expected a JSON array of "
                     "flights, an object with a \"flights\" array, or "
                     "{\"csv\": \"...\"}.")


def run(payload, history, db, skip_duplicates=True):
    """Import rows into history. Returns (new_history, report).

    Nothing is trusted from the file: every row goes through the same
    validation as the add-flight form, and coordinates and distance are
    recomputed rather than read from the payload. A JSON file claiming a
    12,000 km ATH-FCO used to be imported verbatim.
    """
    rows = parse_payload(payload)
    history = list(history)
    existing_ids = {record.get("id") for record in history}
    results = []
    added = skipped = failed = 0

    for index, row in enumerate(rows, start=1):
        label = (f"{row.get('dep_iata', '?')}->{row.get('dest_iata', '?')} "
                 f"{row.get('date', '')}").strip()
        # An id from the payload is honoured so an export round-trips without
        # duplicating, but never allowed to collide with an existing record.
        try:
            record = build_input(row, db)
        except FlightError as exc:
            failed += 1
            results.append({"row": index, "label": label, "status": "failed",
                            "reason": str(exc)})
            continue

        if record["id"] in existing_ids:
            skipped += 1
            results.append({"row": index, "label": label, "status": "skipped",
                            "reason": "Already imported (same id)."})
            continue

        if skip_duplicates:
            clash = find_duplicates(record, history)
            if clash:
                skipped += 1
                results.append({"row": index, "label": label, "status": "skipped",
                                "reason": "A flight with the same date, route "
                                          "and number is already recorded."})
                continue

        history.append(record)
        existing_ids.add(record["id"])
        added += 1
        results.append({"row": index, "label": label, "status": "added",
                        "reason": ""})

    report = {"total": len(rows), "added": added, "skipped": skipped,
              "failed": failed, "rows": results}
    return history, report
