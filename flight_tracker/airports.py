"""The OpenFlights airport database, read with the standard library.

This used to go through pandas, which cost a ~50 MB install and a slow import
to do one read_csv plus some string filtering over 7,698 rows. It also
re-filtered the full frame on every autocomplete keystroke; the search index
here is built once at load.

Columns the old code loaded and never used are surfaced now: Alt (altitude in
feet), TZ (UTC offset in hours), DST, and ICAO.
"""
import csv
import os
from dataclasses import asdict, dataclass

from . import datasets
from .countries import lookup as lookup_country

COLUMNS = ["ID", "Name", "City", "Country", "IATA", "ICAO", "Lat", "Lng",
           "Alt", "TZ", "DST", "TzType", "Type", "Source"]

FEET_PER_METRE = 3.280839895


@dataclass(frozen=True)
class Airport:
    iata: str
    icao: str
    name: str
    city: str
    country: str
    country_iso: str
    continent: str
    lat: float
    lng: float
    elevation_ft: int
    utc_offset: float          # hours, standard time
    dst: str                   # OpenFlights DST rule letter
    tz_name: str               # Olson timezone, e.g. "Europe/Athens"

    @property
    def elevation_m(self):
        return round(self.elevation_ft / FEET_PER_METRE)

    def to_dict(self):
        data = asdict(self)
        data["elevation_m"] = self.elevation_m
        return data

    def summary(self):
        """The compact shape the autocomplete endpoint returns."""
        return {"iata": self.iata, "icao": self.icao, "name": self.name,
                "city": self.city, "country": self.country,
                "continent": self.continent, "elevation_ft": self.elevation_ft,
                "tz_name": self.tz_name, "utc_offset": self.utc_offset}


def _clean(value):
    """OpenFlights writes missing values as \\N."""
    value = (value or "").strip()
    return "" if value in ("\\N", "\\\\N") else value


def _number(value, default=0.0):
    try:
        return float(_clean(value))
    except (TypeError, ValueError):
        return default


class AirportDatabase:
    """Indexed, read-only view over airports.dat."""

    def __init__(self, airports):
        self._by_iata = {}
        self._by_icao = {}
        self._searchable = []
        for airport in airports:
            if airport.iata and len(airport.iata) == 3:
                self._by_iata.setdefault(airport.iata, airport)
                # Pre-lowered haystack so search does no per-keystroke work
                # beyond a substring test.
                self._searchable.append((
                    airport,
                    airport.iata.lower(),
                    f"{airport.name} {airport.city} {airport.country}".lower(),
                    airport.city.lower(),
                ))
            if airport.icao:
                self._by_icao.setdefault(airport.icao, airport)

    def __len__(self):
        return len(self._by_iata)

    def get(self, code):
        """Look up by IATA (3 letters) or ICAO (4 letters)."""
        code = (code or "").strip().upper()
        if not code:
            return None
        return self._by_iata.get(code) or self._by_icao.get(code)

    def search(self, query, limit=10):
        """Autocomplete by IATA prefix, then city/name/country substring."""
        query = (query or "").strip().lower()
        if len(query) < 2:
            return []
        prefix, contains = [], []
        for airport, iata, haystack, city in self._searchable:
            if iata.startswith(query):
                prefix.append(airport)
            elif query in haystack:
                contains.append((self._rank(airport, query, city), airport))
        # Passenger volume is not in this dataset, so rank on the proxies we
        # have: a city-name match beats a buried name match, and a hub is far
        # more likely to be called "International" than a local airstrip.
        contains.sort(key=lambda item: item[0])
        return (prefix + [airport for _, airport in contains])[:limit]

    @staticmethod
    def _rank(airport, query, city):
        return (
            0 if city.startswith(query) else 1 if query in city else 2,
            0 if "international" in airport.name.lower() else 1,
            airport.city,
            airport.name,
        )

    def all(self):
        return list(self._by_iata.values())


def parse(path):
    """Read airports.dat into Airport records."""
    airports = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if len(row) < len(COLUMNS):
                continue
            field = dict(zip(COLUMNS, row, strict=False))
            country = _clean(field["Country"])
            iso, continent = lookup_country(country)
            airports.append(Airport(
                iata=_clean(field["IATA"]).upper(),
                icao=_clean(field["ICAO"]).upper(),
                name=_clean(field["Name"]),
                city=_clean(field["City"]),
                country=country,
                country_iso=iso,
                continent=continent,
                lat=_number(field["Lat"]),
                lng=_number(field["Lng"]),
                elevation_ft=int(_number(field["Alt"])),
                utc_offset=_number(field["TZ"]),
                dst=_clean(field["DST"]),
                tz_name=_clean(field["TzType"]),
            ))
    return airports


def load(path=None):
    """Load (downloading once if needed) and index the airport database."""
    path = path or os.path.join("data", "airports.dat")
    datasets.ensure(datasets.AIRPORTS, path, required=True)
    return AirportDatabase(parse(path))
