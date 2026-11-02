"""Flask application.

Routes are grouped under /api/, with the old unprefixed endpoints kept as
aliases so an older bookmark or script still works.
"""

from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    send_file,
    send_from_directory,
)

from . import aircraft as aircraft_catalogue
from . import config, datasets, exporters, importer
from .airports import load as load_airports
from .flights import (
    CABINS,
    PURPOSES,
    STATUSES,
    FlightError,
    build_input,
    enrich,
    enrich_all,
    find_duplicates,
)
from .settings import (
    ARC_ANIMATIONS,
    ARC_COLOR_MODES,
    GLOBE_TEXTURES,
    UNITS,
    SettingsStore,
)
from .stats import compute as compute_stats
from .storage import ConcurrentModification, Store


def create_app(history_file=None, airports_file=None, settings_file=None,
               countries_file=None):
    app = Flask(__name__, static_folder="../static", template_folder="../templates")
    app.config["JSON_SORT_KEYS"] = False

    db = load_airports(airports_file or config.AIRPORTS_FILE)
    store = Store(history_file or config.HISTORY_FILE)
    settings_store = SettingsStore(settings_file or config.SETTINGS_FILE)
    countries_path = countries_file or config.COUNTRIES_FILE

    # --- helpers ---------------------------------------------------------

    def snapshot(records=None):
        """The payload every mutating endpoint returns: flights + stats."""
        records = store.load() if records is None else records
        flights = enrich_all(records, db)
        settings = settings_store.load()
        return {
            "status": "success",
            "version": store.version(),
            "flights": flights,
            "stats": compute_stats(flights, db, settings),
            "settings": settings,
        }

    def fail(message, code=400, **extra):
        return jsonify({"status": "error", "message": message, **extra}), code

    def commit(records):
        """Save, surfacing a concurrent edit as 409 rather than clobbering."""
        expected = request.headers.get("X-History-Version")
        try:
            store.save(records, expected_version=expected)
        except ConcurrentModification as exc:
            return fail(str(exc), 409, **snapshot())
        return jsonify(snapshot())

    # --- pages -----------------------------------------------------------

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/favicon.ico")
    def favicon():
        return send_from_directory(app.static_folder, "favicon.svg",
                                   mimetype="image/svg+xml")

    # --- reference data --------------------------------------------------

    @app.get("/api/bootstrap")
    def bootstrap():
        """Everything the page needs on load, in one request."""
        payload = snapshot()
        payload["reference"] = {
            "cabins": list(CABINS),
            "statuses": list(STATUSES),
            "purposes": [p for p in PURPOSES if p],
            "aircraft": aircraft_catalogue.canonical_names(),
            "units": list(UNITS),
            "globe_textures": list(GLOBE_TEXTURES),
            "arc_color_modes": list(ARC_COLOR_MODES),
            "arc_animations": list(ARC_ANIMATIONS),
            "airport_count": len(db),
        }
        return jsonify(payload)

    @app.get("/api/countries")
    def countries():
        """Country borders for the choropleth; optional, degrades to empty."""
        if not datasets.is_cached(datasets.COUNTRIES, countries_path):
            datasets.ensure(datasets.COUNTRIES, countries_path, required=False)
        if not datasets.is_cached(datasets.COUNTRIES, countries_path):
            return jsonify({"type": "FeatureCollection", "features": []})
        return send_file(countries_path, mimetype="application/json")

    @app.get("/api/airports/search")
    def search_airports():
        query = request.args.get("q", "")
        limit = min(int(request.args.get("limit", 10) or 10), 25)
        return jsonify([a.summary() for a in db.search(query, limit)])

    @app.get("/api/airports/<code>")
    def get_airport(code):
        airport = db.get(code)
        if airport is None:
            return fail(f"Unknown airport code: {code}", 404)
        return jsonify(airport.to_dict())

    @app.get("/api/aircraft/resolve")
    def resolve_aircraft():
        text = request.args.get("q", "")
        entry = aircraft_catalogue.info(text)
        return jsonify(entry or {"canonical": "", "recognised": False})

    # --- history ---------------------------------------------------------

    @app.get("/api/history")
    def history():
        return jsonify(snapshot())

    @app.get("/api/stats")
    def stats():
        return jsonify(snapshot()["stats"])

    @app.post("/api/flights")
    def add_flight():
        data = request.get_json(silent=True) or {}
        try:
            record = build_input({**data, "id": None}, db)
        except FlightError as exc:
            return fail(str(exc))

        records = store.load()
        if not data.get("allow_duplicate"):
            clash = find_duplicates(record, records)
            if clash:
                return fail(
                    "You already have a flight with this date, route and "
                    "number. Add it anyway?", 409,
                    duplicate_of=[enrich(c, db) for c in clash],
                    needs_confirmation=True)
        records.append(record)
        return commit(records)

    @app.put("/api/flights/<flight_id>")
    def edit_flight(flight_id):
        data = request.get_json(silent=True) or {}
        records = store.load()
        for index, record in enumerate(records):
            if record.get("id") == flight_id:
                try:
                    updated = build_input({**data, "id": flight_id}, db)
                except FlightError as exc:
                    return fail(str(exc))
                records[index] = updated          # keep list position
                response = commit(records)
                # Hand back the pre-edit record so the UI can offer an undo.
                if isinstance(response, tuple):
                    return response
                payload = response.get_json()
                payload["previous"] = record
                return jsonify(payload)
        return fail("Flight not found", 404)

    @app.delete("/api/flights/<flight_id>")
    def delete_flight(flight_id):
        records = store.load()
        remaining = [r for r in records if r.get("id") != flight_id]
        if len(remaining) == len(records):
            return fail("Flight not found", 404)
        removed = next(r for r in records if r.get("id") == flight_id)
        response = commit(remaining)
        if isinstance(response, tuple):
            return response
        payload = response.get_json()
        payload["removed"] = removed
        return jsonify(payload)

    @app.post("/api/flights/restore")
    def restore_flight():
        """Re-insert a record, for Undo on both delete and edit."""
        data = request.get_json(silent=True) or {}
        record = data.get("flight") or data
        try:
            # Validated like any other input: Undo used to append whatever
            # JSON the client sent, unchecked.
            restored = build_input(record, db)
        except FlightError as exc:
            return fail(str(exc))
        records = store.load()
        for index, existing in enumerate(records):
            if existing.get("id") == restored["id"]:
                records[index] = restored
                break
        else:
            records.append(restored)
        return commit(records)

    @app.post("/api/flights/import")
    def import_flights():
        payload = request.get_json(silent=True)
        if payload is None:
            return fail("Import body must be JSON.")
        try:
            records, report = importer.run(
                payload, store.load(), db,
                skip_duplicates=not request.args.get("allow_duplicates"))
        except ValueError as exc:
            return fail(str(exc))
        response = commit(records)
        if isinstance(response, tuple):
            return response
        result = response.get_json()
        result["report"] = report
        return jsonify(result)

    @app.get("/api/export")
    def export():
        fmt = (request.args.get("format") or "json").lower()
        flights = enrich_all(store.load(), db)
        try:
            body, mimetype = exporters.export(flights, fmt)
        except ValueError as exc:
            return fail(str(exc))
        return app.response_class(
            body, mimetype=mimetype,
            headers={"Content-Disposition":
                     f'attachment; filename="flight_history.{fmt}"'})

    # --- settings --------------------------------------------------------

    @app.get("/api/settings")
    def get_settings():
        return jsonify(settings_store.load())

    @app.post("/api/settings")
    def post_settings():
        data = request.get_json(silent=True) or {}
        if data.get("home_iata") and db.get(data["home_iata"]) is None:
            return fail(f"Unknown airport code: {data['home_iata']}")
        settings_store.save(data)
        return jsonify(snapshot())

    # --- errors ----------------------------------------------------------

    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return fail(f"No such endpoint: {request.path}", 404)
        return render_template("index.html"), 200

    @app.errorhandler(500)
    def server_error(exc):  # pragma: no cover - defensive
        return fail(f"Unexpected server error: {exc}", 500)

    # --- back-compatible aliases -----------------------------------------

    @app.get("/get_history")
    def legacy_history():
        return jsonify(enrich_all(store.load(), db))

    @app.get("/search_airport")
    def legacy_search():
        return jsonify([
            {"iata": a.iata, "name": a.name, "city": a.city,
             "country": a.country}
            for a in db.search(request.args.get("q", ""))])

    @app.get("/countries")
    def legacy_countries():
        return countries()

    app.extensions["flight_tracker"] = {
        "db": db, "store": store, "settings": settings_store,
        "countries_path": countries_path,
    }
    return app
