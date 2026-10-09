"""Spherical geometry helpers.

Replaces geopy (and its geographiclib dependency) with a haversine that
matches geopy.distance.great_circle to within 1.5e-10 km, so distances
already stored in flight_history.json do not shift.
"""
import math

EARTH_RADIUS_KM = 6371.009          # mean radius, same value geopy uses
EARTH_CIRCUMFERENCE_KM = 2 * math.pi * EARTH_RADIUS_KM
MOON_DISTANCE_KM = 384_400
KM_PER_MILE = 1.609344


def great_circle_km(start, end):
    """Great-circle distance in km between two (lat, lng) pairs."""
    lat1, lng1 = math.radians(start[0]), math.radians(start[1])
    lat2, lng2 = math.radians(end[0]), math.radians(end[1])
    dlat, dlng = lat2 - lat1, lng2 - lng1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def normalize_lng(lng):
    """Wrap a longitude into [-180, 180)."""
    return (lng + 180) % 360 - 180


def midpoint(start, end):
    """True spherical midpoint of two (lat, lng) pairs.

    Averaging latitude and longitude componentwise -- what the old flight-card
    click handler did -- puts the midpoint of LAX->NRT in the middle of Africa,
    because the longitudes (-118 and +140) average to +11 instead of wrapping
    across the Pacific. This converts to Cartesian first, so it is correct for
    every pair including antimeridian crossings.
    """
    lat1, lng1 = math.radians(start[0]), math.radians(start[1])
    lat2, lng2 = math.radians(end[0]), math.radians(end[1])
    bx = math.cos(lat2) * math.cos(lng2 - lng1)
    by = math.cos(lat2) * math.sin(lng2 - lng1)
    lat = math.atan2(math.sin(lat1) + math.sin(lat2),
                     math.sqrt((math.cos(lat1) + bx) ** 2 + by ** 2))
    lng = lng1 + math.atan2(by, math.cos(lat1) + bx)
    return math.degrees(lat), normalize_lng(math.degrees(lng))


def initial_bearing(start, end):
    """Initial compass bearing in degrees (0-360) from start to end."""
    lat1, lat2 = math.radians(start[0]), math.radians(end[0])
    dlng = math.radians(end[1] - start[1])
    y = math.sin(dlng) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlng)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def crosses_equator(start, end):
    """True if the route changes hemisphere north/south."""
    return (start[0] > 0) != (end[0] > 0)


def crosses_antimeridian(start, end):
    """True if the shorter great-circle path crosses the 180th meridian."""
    return abs(start[1] - end[1]) > 180


def antipode(point):
    """The point diametrically opposite a (lat, lng) pair."""
    return -point[0], normalize_lng(point[1] + 180)


def hemisphere_ns(lat):
    return "N" if lat >= 0 else "S"


def hemisphere_ew(lng):
    return "E" if normalize_lng(lng) >= 0 else "W"


def bounding_view(points):
    """Camera target framing a set of (lat, lng) points.

    Returns (lat, lng, spread_degrees). Longitudes are averaged as unit
    vectors so a spread of points either side of the antimeridian frames
    across the Pacific instead of snapping to the far side of the world.
    """
    if not points:
        return 0.0, 0.0, 180.0
    lat = sum(p[0] for p in points) / len(points)
    x = sum(math.cos(math.radians(p[1])) for p in points) / len(points)
    y = sum(math.sin(math.radians(p[1])) for p in points) / len(points)
    lng = math.degrees(math.atan2(y, x)) if (x or y) else 0.0
    spread = max(
        max(abs(p[0] - lat) for p in points),
        max(abs(normalize_lng(p[1] - lng)) for p in points),
    )
    return lat, normalize_lng(lng), spread
