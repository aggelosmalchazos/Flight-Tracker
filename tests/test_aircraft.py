import pytest

from flight_tracker import aircraft


@pytest.mark.parametrize("text,expected", [
    ("Boeing 737", "Boeing 737"),
    ("Airbus A321", "Airbus A321"),
    ("A321neo", "Airbus A321neo"),
    ("a320neo", "Airbus A320neo"),
    ("  A 320 NEO  ", "Airbus A320neo"),
    ("738", "Boeing 737-800"),
    ("B738", "Boeing 737-800"),
    ("77W", "Boeing 777-300ER"),
    ("b787-9", "Boeing 787-9"),
    ("q400", "De Havilland Dash 8 Q400"),
    ("E190", "Embraer E190"),
])
def test_alias_resolution(text, expected):
    assert aircraft.resolve(text) == expected


@pytest.mark.parametrize("text", ["", None, "Concorde", "Spitfire", "b", "xyz"])
def test_unknown_types_resolve_to_empty(text):
    assert aircraft.resolve(text) == ""


def test_variants_share_a_family():
    """'Airbus A321' and 'A321neo' are different types, one family."""
    assert aircraft.info("Airbus A321")["family"] == "Airbus A320 family"
    assert aircraft.info("A321neo")["family"] == "Airbus A320 family"
    assert aircraft.info("A321neo")["canonical"] != aircraft.info("Airbus A321")["canonical"]


def test_generic_input_stays_generic():
    """"Boeing 737" must not silently become a -800."""
    assert aircraft.resolve("Boeing 737") == "Boeing 737"


def test_manufacturer_and_body():
    assert aircraft.info("A350-900")["manufacturer"] == "Airbus"
    assert aircraft.info("A350-900")["body"] == aircraft.WIDE
    assert aircraft.info("A320")["body"] == aircraft.NARROW
    assert aircraft.info("CRJ900")["body"] == aircraft.REGIONAL


@pytest.mark.parametrize("seat,expected", [
    ("12A", "Window"), ("12F", "Window"),
    ("12C", "Aisle"), ("12D", "Aisle"),
    ("12B", "Middle"), ("12E", "Middle"),
])
def test_seat_position_on_a_narrowbody(seat, expected):
    assert aircraft.seat_detail(seat, "Airbus A320")["position"] == expected


@pytest.mark.parametrize("seat,expected", [
    ("30A", "Window"), ("30K", "Window"),
    ("30C", "Aisle"), ("30D", "Aisle"), ("30G", "Aisle"), ("30H", "Aisle"),
    ("30B", "Middle"), ("30E", "Middle"), ("30F", "Middle"), ("30J", "Middle"),
])
def test_seat_position_on_a_widebody(seat, expected):
    """A 3-4-3 deck: the old hardcoded AFJK/CDG/BEH map got E, F and J wrong."""
    assert aircraft.seat_detail(seat, "Boeing 777-300ER")["position"] == expected


def test_seat_section_scales_with_the_aircraft():
    """The old rule was a flat 'row <= 14 is the front' on every type."""
    # Row 20 is the back third of a 25-row A220 but mid-cabin on a 48-row 777.
    assert aircraft.seat_detail("20A", "Airbus A220-100")["section"] == "Back"
    assert aircraft.seat_detail("20A", "Boeing 777-300ER")["section"] == "Middle"
    assert aircraft.seat_detail("44A", "Boeing 777-300ER")["section"] == "Back"
    # Row 12 was "Front" on everything under the old flat rule; on a 777 it
    # still is, but on a short regional jet it is already mid-cabin.
    assert aircraft.seat_detail("12A", "Boeing 777-300ER")["section"] == "Front"
    assert aircraft.seat_detail("12A", "Bombardier CRJ200")["section"] == "Back"


def test_business_cabin_uses_its_own_layout():
    detail = aircraft.seat_detail("2D", "Airbus A350-900", "Business")
    assert detail["position"] == "Aisle"
    assert not detail["approximate"]


def test_unknown_aircraft_falls_back_and_says_so():
    detail = aircraft.seat_detail("15A", "Unknown Type")
    assert detail["position"] == "Window"
    assert detail["approximate"] is True


def test_seat_side():
    assert aircraft.seat_detail("12A", "Airbus A320")["side"] == "Left"
    assert aircraft.seat_detail("12F", "Airbus A320")["side"] == "Right"
    assert aircraft.seat_detail("30E", "Boeing 777-300ER")["side"] == "Centre"


@pytest.mark.parametrize("seat", ["", None, "ABC", "12", "seat 12A please"])
def test_unparseable_seats(seat):
    assert aircraft.seat_detail(seat, "Airbus A320") is None


def test_leading_zero_seat_parses():
    assert aircraft.parse_seat("03E") == (3, "E")


def test_every_catalogue_entry_is_well_formed():
    for name, (maker, family, body, groups, rows) in aircraft.TYPES.items():
        assert maker and family
        assert body in (aircraft.NARROW, aircraft.WIDE, aircraft.REGIONAL)
        assert groups and all(group.isalpha() for group in groups)
        letters = "".join(groups)
        assert len(letters) == len(set(letters)), f"{name} repeats a seat letter"
        assert rows > 0
        # Every letter must classify as exactly one of the three positions.
        for letter in letters:
            assert aircraft.classify_letter(letter, groups) in (
                "Window", "Middle", "Aisle")
