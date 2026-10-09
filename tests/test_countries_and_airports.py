import pytest

from flight_tracker.countries import CONTINENTS, COUNTRIES, lookup


def test_every_openflights_country_resolves():
    """The timezone-prefix approach left 1,021 airports with no continent."""
    for name, (iso, continent) in COUNTRIES.items():
        assert iso, f"{name} has no ISO code"
        assert continent in CONTINENTS, f"{name} has continent {continent!r}"


def test_the_americas_are_not_one_continent():
    """'America/...' timezones collapsed North and South America into one."""
    assert lookup("United States")[1] == "North America"
    assert lookup("Brazil")[1] == "South America"
    assert lookup("Argentina")[1] == "South America"
    assert lookup("Canada")[1] == "North America"


def test_oceans_are_not_continents():
    """Pacific/Atlantic/Indian timezone prefixes used to count as continents."""
    for name in ("Fiji", "French Polynesia", "Maldives", "Seychelles", "Bermuda"):
        assert lookup(name)[1] in CONTINENTS


def test_name_collisions_resolved():
    """France matched the French Southern Territories feature by name."""
    assert lookup("France") == ("FR", "Europe")
    assert lookup("Norway") == ("NO", "Europe")


def test_lookup_is_forgiving_of_case_and_whitespace():
    assert lookup("  greece ") == ("GR", "Europe")
    assert lookup("GREECE") == ("GR", "Europe")


def test_lookup_unknown_is_empty():
    assert lookup("Atlantis") == ("", "")
    assert lookup("") == ("", "")
    assert lookup(None) == ("", "")


def test_airport_lookup_by_iata_and_icao(db):
    assert db.get("ATH").name.startswith("Eleftherios")
    assert db.get("ath").iata == "ATH"
    assert db.get("LGAV").iata == "ATH"
    assert db.get("") is None
    assert db.get("ZZZZ") is None


def test_previously_unused_columns_are_populated(db):
    """Alt, TZ and ICAO were loaded and then ignored."""
    lpb = db.get("LPB")
    assert lpb.elevation_ft > 13000       # El Alto, the highest major airport
    assert lpb.elevation_m == pytest.approx(4071, abs=2)
    assert db.get("AMS").elevation_ft < 0  # Schiphol is below sea level
    assert db.get("ATH").utc_offset == 2.0
    assert db.get("ATH").tz_name == "Europe/Athens"
    assert db.get("ATH").icao == "LGAV"


def test_search_ranks_the_obvious_answer_first(db):
    assert db.search("athe")[0].iata == "ATH"
    assert db.search("barcel")[0].iata == "BCN"
    assert db.search("new york")[0].iata == "JFK"


def test_search_matches_iata_prefix(db):
    assert "ATH" in [a.iata for a in db.search("ath")]


def test_search_needs_two_characters(db):
    assert db.search("a") == []
    assert db.search("") == []


def test_search_respects_limit(db):
    assert len(db.search("airport", limit=3)) == 3


def test_every_indexed_airport_has_a_three_letter_iata(db):
    assert all(len(a.iata) == 3 for a in db.all())
