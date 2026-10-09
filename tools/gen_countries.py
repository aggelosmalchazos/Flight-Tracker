"""Generate flight_tracker/countries.py from airports.dat + countries.geojson,
with explicit overrides for everything the 110m Natural Earth set gets wrong
or omits.

Run from anywhere when the upstream datasets change:

    python tools/gen_countries.py
"""
import csv
import json
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent
AIRPORTS = REPO / "data" / "airports.dat"
COUNTRIES = REPO / "data" / "countries.geojson"
OUTPUT = REPO / "flight_tracker" / "countries.py"

# OpenFlights country name -> (ISO 3166-1 alpha-2, continent).
# These are either absent from the 110m Natural Earth set (small island
# states/territories it drops) or mapped wrongly by name matching.
OVERRIDES = {
    # --- Name collisions / missing ISO in Natural Earth ---
    'France': ('FR', 'Europe'),
    'Norway': ('NO', 'Europe'),
    # --- Straddling or disputed: one place to change these ---
    'Cyprus': ('CY', 'Europe'),          # ISO says Asia; travellers say Europe
    'Russia': ('RU', 'Europe'),
    'Turkey': ('TR', 'Asia'),            # UN geoscheme: Western Asia
    'Kazakhstan': ('KZ', 'Asia'),
    'Armenia': ('AM', 'Asia'),
    'Azerbaijan': ('AZ', 'Asia'),
    'Georgia': ('GE', 'Asia'),
    # --- Africa ---
    'Congo (Kinshasa)': ('CD', 'Africa'),
    'Congo (Brazzaville)': ('CG', 'Africa'),
    'Seychelles': ('SC', 'Africa'),
    'Cape Verde': ('CV', 'Africa'),
    'Comoros': ('KM', 'Africa'),
    'Reunion': ('RE', 'Africa'),
    'Mauritius': ('MU', 'Africa'),
    'Sao Tome and Principe': ('ST', 'Africa'),
    'Mayotte': ('YT', 'Africa'),
    'Saint Helena': ('SH', 'Africa'),
    'British Indian Ocean Territory': ('IO', 'Africa'),
    # --- Asia ---
    'Maldives': ('MV', 'Asia'),
    'Singapore': ('SG', 'Asia'),
    'Hong Kong': ('HK', 'Asia'),
    'Macau': ('MO', 'Asia'),
    'Bahrain': ('BH', 'Asia'),
    'West Bank': ('PS', 'Asia'),
    'Palau': ('PW', 'Oceania'),
    # --- Europe ---
    'Faroe Islands': ('FO', 'Europe'),
    'Guernsey': ('GG', 'Europe'),
    'Jersey': ('JE', 'Europe'),
    'Isle of Man': ('IM', 'Europe'),
    'Malta': ('MT', 'Europe'),
    'Gibraltar': ('GI', 'Europe'),
    'Svalbard': ('SJ', 'Europe'),
    # --- North America (incl. Central America & Caribbean) ---
    'Guadeloupe': ('GP', 'North America'),
    'Turks and Caicos Islands': ('TC', 'North America'),
    'Netherlands Antilles': ('AN', 'North America'),
    'Saint Vincent and the Grenadines': ('VC', 'North America'),
    'Cayman Islands': ('KY', 'North America'),
    'Virgin Islands': ('VI', 'North America'),
    'British Virgin Islands': ('VG', 'North America'),
    'Saint Pierre and Miquelon': ('PM', 'North America'),
    'Antigua and Barbuda': ('AG', 'North America'),
    'Dominica': ('DM', 'North America'),
    'Saint Kitts and Nevis': ('KN', 'North America'),
    'Saint Lucia': ('LC', 'North America'),
    'Barbados': ('BB', 'North America'),
    'Martinique': ('MQ', 'North America'),
    'Grenada': ('GD', 'North America'),
    'Aruba': ('AW', 'North America'),
    'Anguilla': ('AI', 'North America'),
    'Bermuda': ('BM', 'North America'),
    'Montserrat': ('MS', 'North America'),
    # --- South America ---
    'French Guiana': ('GF', 'South America'),
    # --- Oceania ---
    'French Polynesia': ('PF', 'Oceania'),
    'Kiribati': ('KI', 'Oceania'),
    'Cook Islands': ('CK', 'Oceania'),
    'Marshall Islands': ('MH', 'Oceania'),
    'Tonga': ('TO', 'Oceania'),
    'Micronesia': ('FM', 'Oceania'),
    'Samoa': ('WS', 'Oceania'),
    'Northern Mariana Islands': ('MP', 'Oceania'),
    'Wallis and Futuna': ('WF', 'Oceania'),
    'American Samoa': ('AS', 'Oceania'),
    'Guam': ('GU', 'Oceania'),
    'Christmas Island': ('CX', 'Oceania'),
    'Norfolk Island': ('NF', 'Oceania'),
    'Nauru': ('NR', 'Oceania'),
    'Tuvalu': ('TV', 'Oceania'),
    'Niue': ('NU', 'Oceania'),
    'Cocos (Keeling) Islands': ('CC', 'Oceania'),
    'Midway Islands': ('UM', 'Oceania'),
    'Johnston Atoll': ('UM', 'Oceania'),
    'Wake Island': ('UM', 'Oceania'),
}

NAME_PROPS = ['ADMIN', 'NAME', 'NAME_LONG', 'BRK_NAME', 'SOVEREIGNT', 'GEOUNIT',
              'FORMAL_EN', 'NAME_ALT', 'SUBUNIT', 'NAME_SORT', 'NAME_CIAWF']
CONT = {'North America': 'North America', 'South America': 'South America',
        'Europe': 'Europe', 'Asia': 'Asia', 'Africa': 'Africa',
        'Oceania': 'Oceania', 'Antarctica': 'Antarctica',
        'Seven seas (open ocean)': ''}

rows = list(csv.reader(open(AIRPORTS, encoding='utf-8')))
of_names = sorted({r[3] for r in rows if len(r) > 4 and r[3]})

geo = json.load(open(COUNTRIES, encoding='utf-8'))
idx = {}
for feat in geo['features']:
    p = feat['properties']
    for prop in NAME_PROPS:
        v = p.get(prop)
        if not v or v in ('-99', -99):
            continue
        for part in str(v).split('|'):
            idx.setdefault(part.strip().lower(), p)

table, unresolved = {}, []
for name in of_names:
    if name in OVERRIDES:
        table[name] = OVERRIDES[name]
        continue
    p = idx.get(name.strip().lower())
    if not p:
        unresolved.append(name)
        continue
    iso = p.get('ISO_A2')
    iso = '' if iso in ('-99', -99, None) else str(iso)
    cont = CONT.get(p.get('CONTINENT'), '')
    if not iso or not cont:
        unresolved.append(name)
        continue
    table[name] = (iso, cont)

if unresolved:
    raise SystemExit('Unresolved countries (add to OVERRIDES): ' + repr(unresolved))

out = ['"""ISO country codes and continents for every country in the OpenFlights',
       'airport database.',
       '',
       'Generated by tools/gen_countries.py from airports.dat + countries.geojson.',
       'Do not edit by hand -- change the OVERRIDES table in the generator instead.',
       '',
       'Replaces the old approach of deriving a continent from the Olson timezone',
       'prefix, which collapsed North and South America into one "America" bucket,',
       'counted "Pacific"/"Atlantic"/"Indian" as continents, and produced no',
       'continent at all for the 1,021 airports with no timezone recorded.',
       '"""',
       '',
       'CONTINENTS = ("Africa", "Asia", "Europe", "North America", "South America",',
       '              "Oceania", "Antarctica")',
       '',
       '# OpenFlights country name -> (ISO 3166-1 alpha-2, continent)',
       'COUNTRIES = {']
for name in sorted(table):
    iso, cont = table[name]
    out.append(f'    {name!r}: ({iso!r}, {cont!r}),')
out.append('}')
out.append('''

def lookup(country_name):
    """Return (iso2, continent) for an OpenFlights country name, or ("", "")."""
    if not country_name:
        return "", ""
    hit = COUNTRIES.get(country_name.strip())
    if hit:
        return hit
    # Fall back to a case-insensitive match so hand-edited data still resolves.
    target = country_name.strip().lower()
    for name, value in COUNTRIES.items():
        if name.lower() == target:
            return value
    return "", ""
''')
OUTPUT.write_text('\n'.join(out), encoding='utf-8')
print(f'wrote {len(table)} countries')
