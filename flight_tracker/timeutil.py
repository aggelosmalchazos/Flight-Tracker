"""Local times, real durations and timezone shift.

Departure and arrival times are entered as local clock times, exactly as they
appear on a boarding pass. Converting them to UTC needs each airport's zone,
which is why airports.dat's TzType column (loaded but never used before) now
matters: zoneinfo gives the offset that actually applied on the flight date,
including daylight saving, rather than the single standard offset in the TZ
column.

The arrival date is usually not written on a ticket, so when it is absent we
pick the day offset whose resulting duration is closest to the estimated
block time. For every real schedule that resolves unambiguously.
"""
from datetime import UTC, datetime, timedelta, timezone
from datetime import date as _date
from datetime import time as _time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .estimates import block_hours

#: Day offsets tried when the arrival date is unknown. A sector can land the
#: day before it departed (eastbound across the date line) or two days later
#: (an ultra-long-haul westbound).
_DAY_OFFSETS = (0, 1, -1, 2)


def zone_for(airport):
    """A tzinfo for an airport, from its Olson name or its UTC offset."""
    if airport is None:
        return UTC
    name = getattr(airport, "tz_name", "") or ""
    if name:
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            pass
    offset = getattr(airport, "utc_offset", 0) or 0
    return timezone(timedelta(hours=float(offset)))


def parse_date(value):
    """Parse an ISO date, or None."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        return _date.fromisoformat(value)
    except ValueError:
        return None


def parse_time(value):
    """Parse 'HH:MM', 'HHMM' or 'H:MM' into a time, or None."""
    value = (value or "").strip().replace(".", ":")
    if not value:
        return None
    try:
        if ":" in value:
            return _time.fromisoformat(value if len(value) > 4 else f"0{value}")
        if value.isdigit() and len(value) == 4:
            return _time(int(value[:2]), int(value[2:]))
        if value.isdigit() and len(value) == 3:
            return _time(int(value[0]), int(value[1:]))
    except ValueError:
        return None
    return None


def format_time(value):
    return value.strftime("%H:%M") if value else ""


def part_of_day(moment):
    """Morning / Afternoon / Evening / Night for a local time."""
    if moment is None:
        return ""
    hour = moment.hour
    if 5 <= hour < 12:
        return "Morning"
    if 12 <= hour < 17:
        return "Afternoon"
    if 17 <= hour < 22:
        return "Evening"
    return "Night"


def resolve(date_str, dep_time_str, arr_time_str, dep_airport, arr_airport,
            arr_date_str="", distance_km=0):
    """Work out UTC instants, duration and timezone shift for a sector.

    Returns a dict of derived time fields; keys are absent/None where the
    inputs do not support them, so a flight with no times recorded still
    produces a usable record.
    """
    flight_date = parse_date(date_str)
    dep_time = parse_time(dep_time_str)
    arr_time = parse_time(arr_time_str)

    result = {
        "dep_time": format_time(dep_time),
        "arr_time": format_time(arr_time),
        "dep_utc": None,
        "arr_utc": None,
        "arr_date": "",
        "duration_hours": None,
        "duration_measured": False,
        "duration_suspect": False,
        "timezone_shift_hours": None,
        "overnight": False,
        "red_eye": False,
        "dep_part_of_day": part_of_day(dep_time),
        "arr_part_of_day": part_of_day(arr_time),
    }

    dep_zone = zone_for(dep_airport)
    arr_zone = zone_for(arr_airport)

    # The timezone shift is a property of the route and the date, not of the
    # times, so compute it even for a record with no times recorded. Noon is
    # used purely to land inside the right DST period.
    if flight_date and dep_airport is not None and arr_airport is not None:
        noon = datetime.combine(flight_date, _time(12), tzinfo=dep_zone)
        result["timezone_shift_hours"] = round(
            (noon.astimezone(arr_zone).utcoffset().total_seconds()
             - noon.utcoffset().total_seconds()) / 3600, 2)

    if flight_date and dep_time:
        dep_local = datetime.combine(flight_date, dep_time, tzinfo=dep_zone)
        dep_utc = dep_local.astimezone(UTC)
        result["dep_utc"] = dep_utc.isoformat()

        # Timezone shift is measured at the instants actually flown, so a
        # summer flight between two zones that observe DST differently gets
        # the real figure rather than the standard-time difference.
        dep_offset = dep_local.utcoffset().total_seconds() / 3600

        if arr_time:
            explicit = parse_date(arr_date_str)
            estimate = block_hours(distance_km)
            best = None
            candidates = ([0] if explicit else _DAY_OFFSETS)
            base_date = explicit or flight_date
            for offset in candidates:
                arr_local = datetime.combine(
                    base_date + timedelta(days=offset), arr_time, tzinfo=arr_zone)
                hours = (arr_local.astimezone(UTC) - dep_utc).total_seconds() / 3600
                if hours <= 0 and not explicit:
                    continue
                score = abs(hours - estimate) if estimate else abs(hours)
                if best is None or score < best[0]:
                    best = (score, arr_local, hours)
            if best:
                _, arr_local, hours = best
                arr_offset = arr_local.utcoffset().total_seconds() / 3600
                # A duration far from the estimate usually means a mistyped
                # time or a missing arrival date, so flag it for the UI rather
                # than silently reporting a 20-hour hop.
                suspect = bool(estimate) and abs(hours - estimate) > max(2.0, estimate * 0.5)
                result.update({
                    "arr_utc": arr_local.astimezone(UTC).isoformat(),
                    "arr_date": arr_local.date().isoformat(),
                    "duration_hours": round(hours, 3),
                    "duration_measured": True,
                    "duration_suspect": suspect,
                    "timezone_shift_hours": round(arr_offset - dep_offset, 2),
                    "overnight": arr_local.date() > flight_date,
                })
        else:
            arr_local_guess = (dep_utc + timedelta(hours=block_hours(distance_km))
                               ).astimezone(arr_zone)
            arr_offset = arr_local_guess.utcoffset().total_seconds() / 3600
            result["timezone_shift_hours"] = round(arr_offset - dep_offset, 2)

    # A red-eye is a long sector flown through the night: either it lands in
    # the early morning after an overnight, or it pushes back late. Keying
    # only on a late departure missed the classic 17:25 JFK-LHR, which lands
    # at 05:40; keying only on arrival time missed a 23:30 departure.
    if dep_time and result["duration_hours"] and result["duration_hours"] >= 4:
        lands_early = result["overnight"] and arr_time is not None and arr_time.hour < 11
        departs_late = dep_time.hour >= 21 or dep_time.hour < 2
        result["red_eye"] = bool(lands_early or departs_late)
    return result
