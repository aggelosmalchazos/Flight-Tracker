"""Derived estimates: block time and carbon.

Both are only used when the flight has no measured value. Once departure and
arrival times are recorded, duration comes from the clock (see timeutil) and
these estimates are ignored.
"""

# --- Block time ----------------------------------------------------------

#: Effective speed anchors: (distance km, average airborne speed km/h).
#: A short hop spends most of its time climbing and descending, so its
#: average speed is far below cruise; a long sector approaches cruise.
#:
#: Interpolated linearly between anchors rather than applied as step bands.
#: Stepped bands made the function non-monotonic -- the jump from 750 to
#: 820 km/h at 4000 km predicted a 4,100 km flight (5.45 h) as *shorter*
#: than a 3,900 km one (5.65 h).
_SPEED_ANCHORS = (
    (0.0, 450.0),
    (500.0, 500.0),
    (1000.0, 640.0),
    (2000.0, 750.0),
    (4000.0, 790.0),
    (8000.0, 820.0),
    (16000.0, 835.0),
)

#: Taxi out, taxi in, and the routing inefficiency a great circle ignores.
_FIXED_OVERHEAD_HOURS = 0.45


def _effective_speed(distance_km):
    """Average airborne speed for a sector, interpolated between anchors."""
    if distance_km <= _SPEED_ANCHORS[0][0]:
        return _SPEED_ANCHORS[0][1]
    for (low_km, low_speed), (high_km, high_speed) in zip(
            _SPEED_ANCHORS, _SPEED_ANCHORS[1:], strict=False):
        if distance_km <= high_km:
            fraction = (distance_km - low_km) / (high_km - low_km)
            return low_speed + fraction * (high_speed - low_speed)
    return _SPEED_ANCHORS[-1][1]


def block_hours(distance_km):
    """Estimated block time (gate to gate) in hours for a great-circle distance.

    Calibrated against published schedules: ATH-SKG (300 km) -> 1h04,
    ATH-FCO (1086 km) -> 2h08, ATH-BCN (1904 km) -> 3h01,
    LHR-JFK (5540 km) -> 7h22, LAX-NRT (8754 km) -> 11h06.
    """
    distance_km = max(float(distance_km or 0), 0)
    if not distance_km:
        return 0.0
    return _FIXED_OVERHEAD_HOURS + distance_km / _effective_speed(distance_km)


# --- Carbon --------------------------------------------------------------

#: kg CO2e per passenger-km, from the UK DEFRA greenhouse gas conversion
#: factors for business air travel. These include radiative forcing (the
#: extra warming effect of emissions at altitude), which is why they run
#: roughly twice the fuel-only figure some calculators quote.
#:
#: DEFRA splits by haul rather than by aircraft, and publishes no cabin
#: breakdown for domestic sectors.
_DOMESTIC_FACTOR = 0.2726

_SHORT_HAUL = {
    "economy": 0.1510, "premium economy": 0.1510,
    "business": 0.2265, "first": 0.2265,
}
_LONG_HAUL = {
    "economy": 0.1479, "premium economy": 0.2366,
    "business": 0.4288, "first": 0.5915,
}

#: DEFRA's long-haul threshold.
LONG_HAUL_KM = 3700

#: For the "that is like driving X" comparison: average petrol car,
#: kg CO2e per km, one occupant.
CAR_KG_PER_KM = 0.1704


def _cabin_key(cabin):
    cabin = (cabin or "").strip().lower()
    if cabin in _LONG_HAUL:
        return cabin
    # Tolerate the common shorthands people type.
    if cabin in ("y", "eco", "coach"):
        return "economy"
    if cabin in ("w", "prem", "premium"):
        return "premium economy"
    if cabin in ("j", "c", "biz"):
        return "business"
    if cabin in ("f", "p"):
        return "first"
    return "economy"


def haul(distance_km, domestic=False):
    """"domestic", "short-haul" or "long-haul"."""
    if domestic:
        return "domestic"
    return "long-haul" if (distance_km or 0) >= LONG_HAUL_KM else "short-haul"


def co2_kg(distance_km, cabin="", domestic=False):
    """Estimated per-passenger CO2e in kg for one sector."""
    distance_km = max(float(distance_km or 0), 0)
    if not distance_km:
        return 0.0
    band = haul(distance_km, domestic)
    if band == "domestic":
        factor = _DOMESTIC_FACTOR
    elif band == "short-haul":
        factor = _SHORT_HAUL[_cabin_key(cabin)]
    else:
        factor = _LONG_HAUL[_cabin_key(cabin)]
    return round(distance_km * factor, 1)


def car_km_equivalent(co2):
    """Distance a petrol car would cover for the same emissions."""
    return round(max(float(co2 or 0), 0) / CAR_KG_PER_KM)
