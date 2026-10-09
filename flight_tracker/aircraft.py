"""Canonical aircraft types, with aliases and cabin layouts.

Free-text aircraft entry fragments the "top aircraft" stat: a 23-flight
history already contained "Boeing 737" x9, "Airbus A321" x8, "A321neo" x3,
"Airbus A320" x2 and "A320neo" x1, so the chart was counting spelling
variants rather than aeroplanes.

Every type resolves to a canonical name plus a family, so stats can group at
either level (an Airbus-vs-Boeing split needs the family; "most flown type"
wants the canonical). Generic input stays generic -- "Boeing 737" resolves to
the family-level "Boeing 737", never silently to a -800, because we do not
know the variant and will not invent it.

`seats` is the economy letter layout, used to classify a seat as window,
middle or aisle. `rows` is the typical economy row count, used to place a
seat fore/mid/aft instead of the old flat "row <= 14 is the front" rule,
which was wrong on anything bigger than a narrowbody.
"""
import re

NARROW, WIDE, REGIONAL = "narrowbody", "widebody", "regional"

# canonical -> (manufacturer, family, body, economy letter groups, typical rows)
TYPES = {
    # --- Airbus narrowbodies ---
    "Airbus A220-100":  ("Airbus", "Airbus A220", NARROW, ("AC", "DF"), 25),
    "Airbus A220-300":  ("Airbus", "Airbus A220", NARROW, ("AC", "DF"), 30),
    "Airbus A220":      ("Airbus", "Airbus A220", NARROW, ("AC", "DF"), 28),
    "Airbus A318":      ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 20),
    "Airbus A319":      ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 23),
    "Airbus A319neo":   ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 23),
    "Airbus A320":      ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 30),
    "Airbus A320neo":   ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 31),
    "Airbus A321":      ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 36),
    "Airbus A321neo":   ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 38),
    "Airbus A321LR":    ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 38),
    "Airbus A321XLR":   ("Airbus", "Airbus A320 family", NARROW, ("ABC", "DEF"), 38),
    # --- Airbus widebodies ---
    "Airbus A330-200":  ("Airbus", "Airbus A330", WIDE, ("AC", "DEFG", "HK"), 36),
    "Airbus A330-300":  ("Airbus", "Airbus A330", WIDE, ("AC", "DEFG", "HK"), 44),
    "Airbus A330-900":  ("Airbus", "Airbus A330", WIDE, ("AC", "DEFG", "HK"), 44),
    "Airbus A330":      ("Airbus", "Airbus A330", WIDE, ("AC", "DEFG", "HK"), 40),
    "Airbus A340-300":  ("Airbus", "Airbus A340", WIDE, ("AC", "DEFG", "HK"), 42),
    "Airbus A340-600":  ("Airbus", "Airbus A340", WIDE, ("AC", "DEFG", "HK"), 50),
    "Airbus A340":      ("Airbus", "Airbus A340", WIDE, ("AC", "DEFG", "HK"), 45),
    "Airbus A350-900":  ("Airbus", "Airbus A350", WIDE, ("ABC", "DEFG", "HJK"), 42),
    "Airbus A350-1000": ("Airbus", "Airbus A350", WIDE, ("ABC", "DEFG", "HJK"), 48),
    "Airbus A350":      ("Airbus", "Airbus A350", WIDE, ("ABC", "DEFG", "HJK"), 45),
    "Airbus A380-800":  ("Airbus", "Airbus A380", WIDE, ("ABC", "DEFG", "HJK"), 55),
    "Airbus A380":      ("Airbus", "Airbus A380", WIDE, ("ABC", "DEFG", "HJK"), 55),
    # --- Boeing narrowbodies ---
    "Boeing 717":        ("Boeing", "Boeing 717", NARROW, ("AB", "CDE"), 23),
    "Boeing 737-300":    ("Boeing", "Boeing 737 Classic", NARROW, ("ABC", "DEF"), 24),
    "Boeing 737-400":    ("Boeing", "Boeing 737 Classic", NARROW, ("ABC", "DEF"), 27),
    "Boeing 737-500":    ("Boeing", "Boeing 737 Classic", NARROW, ("ABC", "DEF"), 22),
    "Boeing 737-700":    ("Boeing", "Boeing 737", NARROW, ("ABC", "DEF"), 23),
    "Boeing 737-800":    ("Boeing", "Boeing 737", NARROW, ("ABC", "DEF"), 31),
    "Boeing 737-900":    ("Boeing", "Boeing 737", NARROW, ("ABC", "DEF"), 36),
    "Boeing 737 MAX 7":  ("Boeing", "Boeing 737 MAX", NARROW, ("ABC", "DEF"), 27),
    "Boeing 737 MAX 8":  ("Boeing", "Boeing 737 MAX", NARROW, ("ABC", "DEF"), 32),
    "Boeing 737 MAX 9":  ("Boeing", "Boeing 737 MAX", NARROW, ("ABC", "DEF"), 36),
    "Boeing 737 MAX 10": ("Boeing", "Boeing 737 MAX", NARROW, ("ABC", "DEF"), 39),
    "Boeing 737":        ("Boeing", "Boeing 737", NARROW, ("ABC", "DEF"), 30),
    "Boeing 757-200":    ("Boeing", "Boeing 757", NARROW, ("ABC", "DEF"), 33),
    "Boeing 757-300":    ("Boeing", "Boeing 757", NARROW, ("ABC", "DEF"), 40),
    "Boeing 757":        ("Boeing", "Boeing 757", NARROW, ("ABC", "DEF"), 35),
    # --- Boeing widebodies ---
    "Boeing 747-400":   ("Boeing", "Boeing 747", WIDE, ("ABC", "DEFG", "HJK"), 45),
    "Boeing 747-8":     ("Boeing", "Boeing 747", WIDE, ("ABC", "DEFG", "HJK"), 48),
    "Boeing 747":       ("Boeing", "Boeing 747", WIDE, ("ABC", "DEFG", "HJK"), 45),
    "Boeing 767-300":   ("Boeing", "Boeing 767", WIDE, ("AB", "DEF", "JK"), 35),
    "Boeing 767-400":   ("Boeing", "Boeing 767", WIDE, ("AB", "DEF", "JK"), 38),
    "Boeing 767":       ("Boeing", "Boeing 767", WIDE, ("AB", "DEF", "JK"), 36),
    "Boeing 777-200":   ("Boeing", "Boeing 777", WIDE, ("ABC", "DEFG", "HJK"), 40),
    "Boeing 777-300ER": ("Boeing", "Boeing 777", WIDE, ("ABC", "DEFG", "HJK"), 48),
    "Boeing 777-300":   ("Boeing", "Boeing 777", WIDE, ("ABC", "DEFG", "HJK"), 48),
    "Boeing 777":       ("Boeing", "Boeing 777", WIDE, ("ABC", "DEFG", "HJK"), 44),
    "Boeing 787-8":     ("Boeing", "Boeing 787", WIDE, ("ABC", "DEFG", "HJK"), 31),
    "Boeing 787-9":     ("Boeing", "Boeing 787", WIDE, ("ABC", "DEFG", "HJK"), 36),
    "Boeing 787-10":    ("Boeing", "Boeing 787", WIDE, ("ABC", "DEFG", "HJK"), 40),
    "Boeing 787":       ("Boeing", "Boeing 787", WIDE, ("ABC", "DEFG", "HJK"), 35),
    # --- Regional jets and turboprops ---
    "Embraer E145":        ("Embraer", "Embraer ERJ", REGIONAL, ("A", "CD"), 17),
    "Embraer E170":        ("Embraer", "Embraer E-Jet", REGIONAL, ("AC", "DF"), 18),
    "Embraer E175":        ("Embraer", "Embraer E-Jet", REGIONAL, ("AC", "DF"), 20),
    "Embraer E190":        ("Embraer", "Embraer E-Jet", REGIONAL, ("AC", "DF"), 25),
    "Embraer E195":        ("Embraer", "Embraer E-Jet", REGIONAL, ("AC", "DF"), 29),
    "Embraer E195-E2":     ("Embraer", "Embraer E-Jet E2", REGIONAL, ("AC", "DF"), 31),
    "Bombardier CRJ200":   ("Bombardier", "Bombardier CRJ", REGIONAL, ("AB", "CD"), 13),
    "Bombardier CRJ700":   ("Bombardier", "Bombardier CRJ", REGIONAL, ("AB", "CD"), 17),
    "Bombardier CRJ900":   ("Bombardier", "Bombardier CRJ", REGIONAL, ("AB", "CD"), 21),
    "Bombardier CRJ1000":  ("Bombardier", "Bombardier CRJ", REGIONAL, ("AB", "CD"), 25),
    "De Havilland Dash 8 Q400": ("De Havilland", "Dash 8", REGIONAL, ("AB", "CD"), 19),
    "ATR 42":              ("ATR", "ATR", REGIONAL, ("AB", "CD"), 12),
    "ATR 72":              ("ATR", "ATR", REGIONAL, ("AB", "CD"), 18),
    "Fokker 70":           ("Fokker", "Fokker", REGIONAL, ("AB", "CDE"), 17),
    "Fokker 100":          ("Fokker", "Fokker", REGIONAL, ("AB", "CDE"), 21),
    "Sukhoi Superjet 100": ("Sukhoi", "Sukhoi Superjet", REGIONAL, ("AC", "DF"), 20),
    "COMAC C919":          ("COMAC", "COMAC C919", NARROW, ("ABC", "DEF"), 30),
    "Saab 340":            ("Saab", "Saab", REGIONAL, ("A", "CD"), 11),
}

# Extra spellings people actually type, beyond the canonical names themselves.
_EXTRA_ALIASES = {
    "a220": "Airbus A220", "a2201": "Airbus A220-100", "a2203": "Airbus A220-300",
    "cs100": "Airbus A220-100", "cs300": "Airbus A220-300",
    "a318": "Airbus A318", "a319": "Airbus A319", "a319n": "Airbus A319neo",
    "a320": "Airbus A320", "a320n": "Airbus A320neo", "a320neo": "Airbus A320neo",
    "a321": "Airbus A321", "a321n": "Airbus A321neo", "a321neo": "Airbus A321neo",
    "a321lr": "Airbus A321LR", "a321xlr": "Airbus A321XLR",
    "a330": "Airbus A330", "a332": "Airbus A330-200", "a333": "Airbus A330-300",
    "a339": "Airbus A330-900", "a330neo": "Airbus A330-900",
    "a340": "Airbus A340", "a343": "Airbus A340-300", "a346": "Airbus A340-600",
    "a350": "Airbus A350", "a359": "Airbus A350-900", "a35k": "Airbus A350-1000",
    "a380": "Airbus A380", "a388": "Airbus A380-800",
    "b717": "Boeing 717", "717": "Boeing 717",
    "737": "Boeing 737", "b737": "Boeing 737",
    "733": "Boeing 737-300", "734": "Boeing 737-400", "735": "Boeing 737-500",
    "73g": "Boeing 737-700", "737700": "Boeing 737-700",
    "738": "Boeing 737-800", "737800": "Boeing 737-800",
    "739": "Boeing 737-900", "737900": "Boeing 737-900",
    "7m7": "Boeing 737 MAX 7", "7m8": "Boeing 737 MAX 8",
    "7m9": "Boeing 737 MAX 9", "7m10": "Boeing 737 MAX 10",
    "737max": "Boeing 737 MAX 8", "737max7": "Boeing 737 MAX 7",
    "737max8": "Boeing 737 MAX 8", "737max9": "Boeing 737 MAX 9",
    "737max10": "Boeing 737 MAX 10", "max8": "Boeing 737 MAX 8",
    "max9": "Boeing 737 MAX 9",
    "747": "Boeing 747", "744": "Boeing 747-400", "748": "Boeing 747-8",
    "7478": "Boeing 747-8", "747400": "Boeing 747-400",
    "757": "Boeing 757", "752": "Boeing 757-200", "753": "Boeing 757-300",
    "767": "Boeing 767", "763": "Boeing 767-300", "764": "Boeing 767-400",
    "777": "Boeing 777", "772": "Boeing 777-200", "773": "Boeing 777-300",
    "77w": "Boeing 777-300ER", "777300er": "Boeing 777-300ER",
    "787": "Boeing 787", "788": "Boeing 787-8", "789": "Boeing 787-9",
    "78x": "Boeing 787-10", "78710": "Boeing 787-10",
    "dreamliner": "Boeing 787",
    "e145": "Embraer E145", "erj145": "Embraer E145", "er4": "Embraer E145",
    "e170": "Embraer E170", "e175": "Embraer E175", "e190": "Embraer E190",
    "e195": "Embraer E195", "e195e2": "Embraer E195-E2",
    "erj170": "Embraer E170", "erj175": "Embraer E175",
    "erj190": "Embraer E190", "erj195": "Embraer E195",
    "embraer190": "Embraer E190", "embraer195": "Embraer E195",
    "crj": "Bombardier CRJ200", "crj2": "Bombardier CRJ200",
    "crj200": "Bombardier CRJ200", "crj7": "Bombardier CRJ700",
    "crj700": "Bombardier CRJ700", "crj9": "Bombardier CRJ900",
    "crj900": "Bombardier CRJ900", "crj1000": "Bombardier CRJ1000",
    "dash8": "De Havilland Dash 8 Q400", "q400": "De Havilland Dash 8 Q400",
    "dh4": "De Havilland Dash 8 Q400",
    "atr42": "ATR 42", "at4": "ATR 42", "atr72": "ATR 72", "at7": "ATR 72",
    "f70": "Fokker 70", "fokker70": "Fokker 70",
    "f100": "Fokker 100", "fokker100": "Fokker 100",
    "ssj100": "Sukhoi Superjet 100", "superjet": "Sukhoi Superjet 100",
    "sukhoisuperjet": "Sukhoi Superjet 100",
    "c919": "COMAC C919", "saab340": "Saab 340",
}


def _key(text):
    """Normalise free text to an alias key: lowercase, alphanumeric only."""
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


# Canonical names are their own aliases, as are the names minus the
# manufacturer prefix ("A321neo" -> "Airbus A321neo").
ALIASES = {}
for _canonical in TYPES:
    ALIASES[_key(_canonical)] = _canonical
    _manufacturer = TYPES[_canonical][0]
    _short = _canonical[len(_manufacturer):].strip()
    if _short:
        ALIASES.setdefault(_key(_short), _canonical)
ALIASES.update(_EXTRA_ALIASES)


def resolve(text):
    """Resolve free-text aircraft input to a canonical name, or "" if unknown.

    Unknown input is preserved verbatim by the caller rather than discarded --
    better a type we cannot classify than a lost record.
    """
    key = _key(text)
    hit = ALIASES.get(key)
    if hit:
        return hit
    # Airlines and schedules often prefix Boeing types with a B ("B738",
    # "B787-9"), and Airbus types occasionally with an A already covered by
    # the canonical names.
    if len(key) > 1 and key[0] == "b" and key[1].isdigit():
        return ALIASES.get(key[1:], "")
    return ""


def info(text):
    """Return the catalogue entry for free-text input, or None."""
    canonical = resolve(text)
    if not canonical:
        return None
    manufacturer, family, body, seats, rows = TYPES[canonical]
    return {"canonical": canonical, "manufacturer": manufacturer,
            "family": family, "body": body, "seat_groups": seats,
            "typical_rows": rows}


def canonical_names():
    """All canonical names, for the datalist in the add-flight form."""
    return sorted(TYPES)


# --- Seat classification -------------------------------------------------

#: Letter layouts for premium cabins, which differ from the economy deck.
_CABIN_LAYOUTS = {
    # Business/first on a widebody is near-universally 1-2-1 these days.
    (WIDE, "business"): ("A", "DG", "K"),
    (WIDE, "first"): ("A", "DG", "K"),
    (WIDE, "premium economy"): ("AC", "DEF", "HK"),
    # Domestic first / European business on a narrowbody is 2-2.
    (NARROW, "business"): ("AC", "DF"),
    (NARROW, "first"): ("AC", "DF"),
    (REGIONAL, "business"): ("A", "CD"),
    (REGIONAL, "first"): ("AC", "DF"),
}

#: Fallback when the aircraft is unknown: assume a 3-3 single-aisle deck,
#: which covers the A320 family and 737 and so most flights people log.
_DEFAULT_GROUPS = ("ABC", "DEF")
_DEFAULT_ROWS = 30


def seat_groups(aircraft=None, cabin=""):
    """Letter groups for a cabin, and whether the answer is a guess."""
    entry = info(aircraft)
    cabin_key = (cabin or "").strip().lower()
    if entry:
        override = _CABIN_LAYOUTS.get((entry["body"], cabin_key))
        if override:
            return override, False
        return entry["seat_groups"], False
    if cabin_key:
        for body in (NARROW, WIDE, REGIONAL):
            override = _CABIN_LAYOUTS.get((body, cabin_key))
            if override and body == NARROW:
                return override, True
    return _DEFAULT_GROUPS, True


def classify_letter(letter, groups):
    """Window, Middle or Aisle for a seat letter in a given layout."""
    letter = (letter or "").upper()
    if not letter or not groups:
        return ""
    window = {groups[0][0], groups[-1][-1]}
    aisle = set()
    for index, group in enumerate(groups):
        if index > 0:
            aisle.add(group[0])
        if index < len(groups) - 1:
            aisle.add(group[-1])
    if letter not in "".join(groups):
        return ""
    if letter in window:
        return "Window"
    if letter in aisle:
        return "Aisle"
    return "Middle"


_SEAT_RE = re.compile(r"^\s*(\d{1,3})\s*([A-Z])\s*$", re.I)


def parse_seat(seat):
    """Split a seat like '12A' or '03E' into (row, letter), or (None, '')."""
    match = _SEAT_RE.match(str(seat or ""))
    if not match:
        return None, ""
    return int(match.group(1)), match.group(2).upper()


def seat_detail(seat, aircraft=None, cabin=""):
    """Everything derivable about a seat.

    Returns position (Window/Middle/Aisle), side (Left/Right/Centre), section
    (Front/Middle/Back) and `approximate`, which is True when the aircraft type
    was unknown and a 3-3 deck had to be assumed.
    """
    row, letter = parse_seat(seat)
    if row is None:
        return None
    groups, guessed = seat_groups(aircraft, cabin)
    entry = info(aircraft)
    rows = entry["typical_rows"] if entry else _DEFAULT_ROWS
    position = classify_letter(letter, groups)
    if not position:
        # Letter outside the assumed layout, e.g. 'K' on a 3-3 deck: the
        # layout guess is wrong, so report the row facts and nothing more.
        position, guessed = "", True

    letters = "".join(groups)
    side = ""
    if position:
        index = letters.index(letter)
        if len(groups) >= 3 and letter in groups[len(groups) // 2]:
            side = "Centre"
        else:
            side = "Left" if index < len(letters) / 2 else "Right"

    # Thirds of the typical deck, so "front" means front of this aircraft
    # rather than the old flat row <= 14.
    third = max(rows, 1) / 3
    section = "Front" if row <= third else "Middle" if row <= 2 * third else "Back"

    return {"row": row, "letter": letter, "position": position, "side": side,
            "section": section, "approximate": guessed}
