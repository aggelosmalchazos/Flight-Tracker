"""Everything derived from a whole history.

Computed server-side so it can be tested; the browser only renders what comes
back. The old frontend recomputed a handful of these inline on every mutation
and had no way to verify any of them.
"""
from collections import Counter, defaultdict
from datetime import date

from .estimates import car_km_equivalent
from .geo import (
    EARTH_CIRCUMFERENCE_KM,
    MOON_DISTANCE_KM,
    great_circle_km,
    hemisphere_ew,
    hemisphere_ns,
)

MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _flown(flights):
    """Only sectors actually flown; a cancelled booking is not a flight."""
    return [f for f in flights if f.get("status") != "cancelled"
            and f.get("resolved")]


def _parse(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _top(counter, limit=None):
    """Counter -> list of {name, count}, ties broken alphabetically."""
    items = sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0])))
    if limit:
        items = items[:limit]
    return [{"name": name, "count": count} for name, count in items]


def _fold_other(counter, limit=5, label="Other"):
    """Top N plus an Other bucket, for doughnut charts."""
    items = sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0])))
    head, tail = items[:limit], items[limit:]
    out = [{"name": name, "count": count} for name, count in head]
    if tail:
        out.append({"name": label, "count": sum(count for _, count in tail)})
    return out


def compute(flights, db, settings=None):
    """Build the full stats bundle."""
    settings = settings or {}
    routing = float(settings.get("routing_factor") or 1.0)
    flown = _flown(flights)
    home = db.get(settings.get("home_iata")) if settings.get("home_iata") else None

    totals = _totals(flown, flights, routing)
    bundle = {
        "totals": totals,
        "records": _records(flown, db, home, routing),
        "breakdowns": _breakdowns(flown),
        "series": _series(flown, routing),
        "home": {"iata": home.iata, "name": home.name, "city": home.city,
                 "country": home.country} if home else None,
        "data_quality": _data_quality(flights),
    }
    return bundle


# --- totals --------------------------------------------------------------

def _totals(flown, all_flights, routing):
    distance = sum(f.get("distance_km", 0) for f in flown) * routing
    duration = sum(f.get("duration_hours") or 0 for f in flown)
    measured = sum(1 for f in flown if f.get("duration_measured"))
    co2 = sum(f.get("co2_kg", 0) for f in flown) * routing

    countries, continents, airports, airframes = set(), set(), set(), set()
    airlines, types = set(), set()
    tz_hours = 0.0
    for flight in flown:
        for side in ("dep", "dest"):
            if flight.get(f"{side}_country_iso"):
                countries.add(flight[f"{side}_country_iso"])
            if flight.get(f"{side}_continent"):
                continents.add(flight[f"{side}_continent"])
            if flight.get(f"{side}_iata"):
                airports.add(flight[f"{side}_iata"])
        if flight.get("registration"):
            airframes.add(flight["registration"])
        if flight.get("airline"):
            airlines.add(flight["airline"])
        if flight.get("aircraft_type"):
            types.add(flight["aircraft_type"])
        tz_hours += abs(flight.get("timezone_shift_hours") or 0)

    delays = [f["delay_minutes"] for f in flown
              if isinstance(f.get("delay_minutes"), int)]
    statuses = Counter(f.get("status", "completed") for f in all_flights)

    return {
        "flights": len(flown),
        "distance_km": round(distance, 1),
        "distance_mi": round(distance / 1.609344, 1),
        "duration_hours": round(duration, 2),
        "duration_measured_count": measured,
        "average_distance_km": round(distance / len(flown), 1) if flown else 0,
        "average_duration_hours": round(duration / len(flown), 2) if flown else 0,
        "co2_kg": round(co2, 1),
        "co2_tonnes": round(co2 / 1000, 2),
        "co2_car_km": car_km_equivalent(co2),
        "countries": len(countries),
        "country_codes": sorted(countries),
        "continents": len(continents),
        "continent_names": sorted(continents),
        "airports": len(airports),
        "airlines": len(airlines),
        "aircraft_types": len(types),
        "airframes": len(airframes),
        "domestic": sum(1 for f in flown if f.get("domestic")),
        "international": sum(1 for f in flown if not f.get("domestic")),
        "equator_crossings": sum(1 for f in flown if f.get("crosses_equator")),
        "antimeridian_crossings": sum(1 for f in flown
                                      if f.get("crosses_antimeridian")),
        "timezone_hours_crossed": round(tz_hours, 1),
        "red_eyes": sum(1 for f in flown if f.get("red_eye")),
        "overnights": sum(1 for f in flown if f.get("overnight")),
        "earth_laps": round(distance / EARTH_CIRCUMFERENCE_KM, 3),
        "moon_fraction": round(distance / MOON_DISTANCE_KM, 4),
        "delay_average_minutes": round(sum(delays) / len(delays), 1) if delays else None,
        "delay_reported_count": len(delays),
        "on_time_rate": (round(100 * sum(1 for d in delays if d <= 15) / len(delays), 1)
                         if delays else None),
        "cancelled": statuses.get("cancelled", 0),
        "diverted": statuses.get("diverted", 0),
    }


# --- records -------------------------------------------------------------

def _records(flown, db, home, routing):
    if not flown:
        return {}

    def extreme(key, pick):
        candidates = [f for f in flown if f.get(key)]
        return pick(candidates, key=lambda f: f[key]) if candidates else None

    def brief(flight, value=None, unit=""):
        if not flight:
            return None
        return {"label": flight.get("label", ""), "date": flight.get("date", ""),
                "flight_no": flight.get("flight_no", ""),
                "airline": flight.get("airline", ""),
                "value": value, "unit": unit, "id": flight.get("id")}

    longest = extreme("distance_km", max)
    shortest = extreme("distance_km", min)
    slowest = extreme("duration_hours", max)

    # Routes, direction-agnostic: ATH-FCO and FCO-ATH are the same pair.
    routes = Counter()
    airports_seen = Counter()
    for flight in flown:
        pair = tuple(sorted((flight.get("dep_iata", ""), flight.get("dest_iata", ""))))
        routes[" ↔ ".join(pair)] += 1
        airports_seen[flight.get("dep_iata", "")] += 1
        airports_seen[flight.get("dest_iata", "")] += 1
    airports_seen.pop("", None)

    # Highest and lowest airfield touched.
    elevations = []
    for flight in flown:
        for side in ("dep", "dest"):
            code, elevation = flight.get(f"{side}_iata"), flight.get(f"{side}_elevation_ft")
            if code and elevation is not None:
                elevations.append((elevation, code, flight.get(f"{side}_name", "")))
    highest = max(elevations) if elevations else None
    lowest = min(elevations) if elevations else None

    # Extremes of latitude, and distance from home.
    points = {}
    for flight in flown:
        for side, lat_key, lng_key in (("dep", "startLat", "startLng"),
                                       ("dest", "endLat", "endLng")):
            code = flight.get(f"{side}_iata")
            if code and flight.get(lat_key) is not None:
                points[code] = (flight[lat_key], flight[lng_key],
                                flight.get(f"{side}_name", ""))
    northernmost = max(points.items(), key=lambda kv: kv[1][0]) if points else None
    southernmost = min(points.items(), key=lambda kv: kv[1][0]) if points else None

    furthest = None
    if home and points:
        ranked = sorted(
            ((great_circle_km((home.lat, home.lng), (lat, lng)), code, name)
             for code, (lat, lng, name) in points.items()),
            reverse=True)
        if ranked and ranked[0][1] != home.iata:
            furthest = ranked[0]
        elif len(ranked) > 1:
            furthest = ranked[1]

    dates = sorted(d for d in (_parse(f.get("date")) for f in flown) if d)
    gap = streak = None
    if len(dates) > 1:
        gaps = [(b - a).days for a, b in zip(dates, dates[1:], strict=False)]
        widest = max(gaps)
        index = gaps.index(widest)
        gap = {"days": widest, "from": dates[index].isoformat(),
               "to": dates[index + 1].isoformat()}
        streak = _longest_month_streak(dates)

    return {
        "longest": brief(longest, round((longest or {}).get("distance_km", 0) * routing, 1), "km"),
        "shortest": brief(shortest, round((shortest or {}).get("distance_km", 0) * routing, 1), "km"),
        "longest_duration": brief(slowest, round((slowest or {}).get("duration_hours", 0), 2), "h"),
        "most_flown_route": (lambda r: {"name": r[0][0], "count": r[0][1]} if r else None)(routes.most_common(1)),
        "most_visited_airport": (lambda a: {"name": a[0][0], "count": a[0][1],
                                            "detail": _airport_label(db, a[0][0])}
                                 if a else None)(airports_seen.most_common(1)),
        "highest_airport": {"iata": highest[1], "name": highest[2],
                            "elevation_ft": highest[0],
                            "elevation_m": round(highest[0] / 3.280839895)} if highest else None,
        "lowest_airport": {"iata": lowest[1], "name": lowest[2],
                           "elevation_ft": lowest[0],
                           "elevation_m": round(lowest[0] / 3.280839895)} if lowest else None,
        "northernmost": {"iata": northernmost[0], "name": northernmost[1][2],
                         "lat": round(northernmost[1][0], 2)} if northernmost else None,
        "southernmost": {"iata": southernmost[0], "name": southernmost[1][2],
                         "lat": round(southernmost[1][0], 2)} if southernmost else None,
        "furthest_from_home": {"iata": furthest[1], "name": furthest[2],
                               "distance_km": round(furthest[0], 1)} if furthest else None,
        "first_flight": dates[0].isoformat() if dates else None,
        "last_flight": dates[-1].isoformat() if dates else None,
        "longest_gap": gap,
        "longest_streak_months": streak,
        "hemispheres": sorted({hemisphere_ns(lat) for lat, _, _ in points.values()} |
                              {hemisphere_ew(lng) for _, lng, _ in points.values()}),
    }


def _airport_label(db, iata):
    airport = db.get(iata)
    return f"{airport.city}, {airport.country}" if airport else ""


def _longest_month_streak(dates):
    """Longest run of consecutive calendar months containing a flight."""
    months = sorted({(d.year, d.month) for d in dates})
    best = current = 1
    start = best_start = months[0]
    for previous, month in zip(months, months[1:], strict=False):
        expected = (previous[0] + 1, 1) if previous[1] == 12 else (previous[0], previous[1] + 1)
        if month == expected:
            current += 1
        else:
            current, start = 1, month
        if current > best:
            best, best_start = current, start
    end_index = months.index(best_start) + best - 1
    end = months[end_index]
    return {"months": best,
            "from": f"{best_start[0]}-{best_start[1]:02d}",
            "to": f"{end[0]}-{end[1]:02d}"}


# --- breakdowns ----------------------------------------------------------

def _breakdowns(flown):
    airlines, types, families = Counter(), Counter(), Counter()
    manufacturers, bodies = Counter(), Counter()
    cabins, positions, sections, sides = Counter(), Counter(), Counter(), Counter()
    purposes, hauls, parts = Counter(), Counter(), Counter()
    departures, arrivals = Counter(), Counter()
    countries, continents = Counter(), Counter()
    registrations = Counter()

    for flight in flown:
        if flight.get("airline"):
            airlines[flight["airline"]] += 1
        if flight.get("aircraft_type"):
            types[flight["aircraft_type"]] += 1
        if flight.get("aircraft_family"):
            families[flight["aircraft_family"]] += 1
        manufacturers[flight.get("aircraft_manufacturer") or "Unknown"] += 1
        bodies[flight.get("aircraft_body") or "Unknown"] += 1
        if flight.get("cabin"):
            cabins[flight["cabin"]] += 1
        if flight.get("seat_position"):
            positions[flight["seat_position"]] += 1
        if flight.get("seat_section"):
            sections[flight["seat_section"]] += 1
        if flight.get("seat_side"):
            sides[flight["seat_side"]] += 1
        if flight.get("purpose"):
            purposes[flight["purpose"].title()] += 1
        if flight.get("haul"):
            hauls[flight["haul"].replace("-", " ").title()] += 1
        if flight.get("dep_part_of_day"):
            parts[flight["dep_part_of_day"]] += 1
        if flight.get("dep_iata"):
            departures[flight["dep_iata"]] += 1
        if flight.get("dest_iata"):
            arrivals[flight["dest_iata"]] += 1
        if flight.get("registration"):
            registrations[flight["registration"]] += 1
        for side in ("dep", "dest"):
            if flight.get(f"{side}_country"):
                countries[flight[f"{side}_country"]] += 1
            if flight.get(f"{side}_continent"):
                continents[flight[f"{side}_continent"]] += 1

    busiest = departures + arrivals
    top_airports = [name for name, _ in busiest.most_common(8)]

    return {
        "airlines": _fold_other(airlines, 5),
        "airlines_all": _top(airlines),
        "aircraft_types": _top(types, 8),
        "aircraft_families": _fold_other(families, 5),
        "manufacturers": _fold_other(manufacturers, 4),
        "bodies": _top(bodies),
        "cabins": _top(cabins),
        "seat_positions": _top(positions),
        "seat_sections": _top(sections),
        "seat_sides": _top(sides),
        "purposes": _top(purposes),
        "hauls": _top(hauls),
        "departure_parts": _top(parts),
        "countries": _top(countries),
        "continents": _top(continents),
        # Departures vs arrivals per airport says more than one combined bar.
        "airport_traffic": [
            {"name": code, "departures": departures.get(code, 0),
             "arrivals": arrivals.get(code, 0),
             "count": busiest.get(code, 0)}
            for code in top_airports
        ],
        "repeat_airframes": [
            {"name": reg, "count": count}
            for reg, count in registrations.most_common() if count > 1
        ],
    }


# --- time series ---------------------------------------------------------

def _series(flown, routing):
    by_year_distance = defaultdict(float)
    by_year_count = Counter()
    by_year_co2 = defaultdict(float)
    by_month = Counter()
    by_weekday = Counter()
    by_hour = Counter()
    first_seen = {}
    dated = []

    for flight in flown:
        when = _parse(flight.get("date"))
        distance = flight.get("distance_km", 0) * routing
        if when:
            by_year_distance[when.year] += distance
            by_year_count[when.year] += 1
            by_year_co2[when.year] += flight.get("co2_kg", 0) * routing
            by_month[when.month] += 1
            by_weekday[when.weekday()] += 1
            dated.append((when, distance, flight))
            for side in ("dep", "dest"):
                code = flight.get(f"{side}_iata")
                if code and code not in first_seen:
                    first_seen[code] = when.year
        hour = (flight.get("dep_time") or "")[:2]
        if hour.isdigit():
            by_hour[int(hour)] += 1

    # Years with no flights are real information -- the old chart dropped them
    # from the axis entirely, so a two-year gap looked like two busy years
    # side by side.
    years = []
    if by_year_count:
        for year in range(min(by_year_count), max(by_year_count) + 1):
            years.append({
                "year": year,
                "distance_km": round(by_year_distance.get(year, 0.0), 1),
                "flights": by_year_count.get(year, 0),
                "co2_kg": round(by_year_co2.get(year, 0.0), 1),
                "new_airports": sum(1 for v in first_seen.values() if v == year),
            })

    dated.sort(key=lambda item: item[0])
    cumulative, running = [], 0.0
    for when, distance, _ in dated:
        running += distance
        cumulative.append({"date": when.isoformat(), "distance_km": round(running, 1)})

    return {
        "years": years,
        "cumulative_distance": cumulative,
        "months": [{"name": MONTH_NAMES[m - 1], "count": by_month.get(m, 0)}
                   for m in range(1, 13)],
        "weekdays": [{"name": WEEKDAY_NAMES[d], "count": by_weekday.get(d, 0)}
                     for d in range(7)],
        "departure_hours": [{"hour": h, "count": by_hour.get(h, 0)}
                            for h in range(24)] if by_hour else [],
    }


# --- data quality --------------------------------------------------------

def _data_quality(flights):
    """What is missing or suspect, so the UI can nudge rather than hide it."""
    total = len(flights)
    return {
        "total": total,
        "unresolved": [{"id": f.get("id"), "label": f.get("label", ""),
                        "reason": f.get("unresolved_reason", "")}
                       for f in flights if not f.get("resolved")],
        "missing_times": sum(1 for f in flights if not f.get("dep_time")),
        "missing_aircraft": sum(1 for f in flights if not f.get("aircraft")),
        "unrecognised_aircraft": sorted({
            f["aircraft"] for f in flights
            if f.get("aircraft") and not f.get("aircraft_recognised")}),
        "missing_registration": sum(1 for f in flights if not f.get("registration")),
        "missing_seat": sum(1 for f in flights if not f.get("seat")),
        "missing_cabin": sum(1 for f in flights if not f.get("cabin")),
        "suspect_durations": [{"id": f.get("id"), "label": f.get("label", ""),
                               "hours": f.get("duration_hours")}
                              for f in flights if f.get("duration_suspect")],
        "approximate_seats": sum(1 for f in flights if f.get("seat_approximate")),
    }
