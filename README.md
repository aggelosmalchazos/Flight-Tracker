# Personal 3D Flight Tracker

[![Security checks](https://github.com/aggelosmalchazos/Flight-Tracker/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/aggelosmalchazos/Flight-Tracker/actions/workflows/security.yml)

Log flights and see them on an interactive 3D globe, with statistics derived
from the log.

![The globe with flight arcs and visited countries](preview_globe.jpg)

![The statistics dashboard](preview_globe_stats.jpg)

> The screenshots above are from an earlier version and do not yet show the
> timeline scrubber, settings tab or the current charts.

## Features

### Globe
- **One arc per route, not per flight.** A flight log is usually dominated by
  a handful of routes, so arc *width* carries how many times each one has been
  flown. A frequently flown route used to stack into a fan of overlapping
  arcs, the topmost sitting higher than most long-haul routes; it is now a
  single thick line. Arc height follows distance instead, so short hops stay
  low and long hauls climb.
- **Click an arc to open the route** — the history list narrows to the flights
  behind it, with the rest of the globe dimmed.
- **Arcs draw themselves in** from their origin, staggered, then settle into a
  gap gliding slowly along each route. Slow, normal or off, in Settings.
- Flight arcs over NASA Blue Marble imagery, with a starfield, topographic
  bump mapping and an atmosphere glow.
- **A timeline scrubber.** Drag through the log by date, or press play and
  watch the network build up from the first flight to the last.
- **Colour arcs by times flown, haul length, cabin, airline or manufacturer**,
  with a legend that follows the choice. Times flown is the default, so colour
  and width reinforce one another until another mode is chosen. Colouring by
  airline splits a route flown with two carriers into one arc each, while width
  keeps meaning "times flown" throughout.
- **Visited-country shading**, matched by ISO country code.
- **Solar terminator**, showing where it is currently day and night.
- **Four Earth textures** (Blue Marble, night lights, daylight, dark).
- **Click an airport dot** to fly to it.
- **Airport dots** sized by traffic, with IATA labels on the busiest and a
  pulsing ring on the top three, so hubs stand out instead of every airport
  pulsing at once.
- **Save the current view as a PNG.**

### Statistics
- Distance, time aboard, countries, continents, airports, airlines, aircraft
  types and distinct airframes.
- Records: longest and shortest flight, longest time aboard, most-flown route,
  most-visited airport, highest and lowest airfield, northernmost and
  southernmost point, furthest from home, longest gap between flights, longest
  monthly streak, hemispheres reached.
- Charts: distance by year (including years with no flights), cumulative
  distance, flights by month and weekday, departure time of day, busiest
  airports split into departures and arrivals, airlines, aircraft families,
  manufacturers, cabin, window/middle/aisle, haul and carbon by year.
- Fun scale: how many times around the Earth, and how far towards the Moon.
- Every chart has a data table beneath it.
- A **"gaps in the data"** panel naming which statistics are incomplete and
  which field would fill them in.

### Logging a flight
- **Live route preview**: distance, estimated block time, carbon and timezone
  shift appear while typing, so a mistyped IATA code is obvious at once.
- **Real durations.** Enter the local departure and arrival times from the
  ticket and the duration is measured rather than estimated, with the arrival
  date inferred (including across the date line) and the timezone shift
  computed with daylight saving applied for that date.
- **Aircraft are canonicalised**: `738`, `B738` and `Boeing 737-800` all become
  one type, and variants roll up into families, so an A320neo and an A321 both
  count towards the A320 family.
- **Seat position from the aircraft's actual cabin layout** — window, middle or
  aisle, left or right, fore, mid or aft.
- Fields: flight number, date, route, times, airline, aircraft, registration,
  seat, cabin, fare class, status (completed/cancelled/diverted), delay,
  purpose and free-text notes.
- Duplicate detection, full edit and delete, and **undo for both**.
- Autocomplete across the whole OpenFlights database, plus suggestions drawn
  from the airlines, aircraft and registrations already logged.

### Data
- **Import** from JSON or CSV, with a **per-row report** saying exactly which
  rows were added, skipped or rejected and why. Column headers are flexible
  (`from`/`dep`/`origin` all work).
- **Export** to JSON, CSV, GPX or KML. GPX and KML open in Google Earth and
  most mapping software.
- **Atomic saves with rotating backups** (`.bak.1` … `.bak.5`). A second tab
  editing the same file is detected instead of silently overwriting.
- **Genuinely offline.** The libraries and Earth textures are served from this
  repository, and the airport database and country borders are cached on first
  run. Set `FLIGHT_TRACKER_OFFLINE=1` to forbid network access entirely.

### Settings
Home airport (which unlocks the distance-from-home records), kilometres or
miles, a routing allowance for the fact that aircraft do not fly exact great
circles, globe texture, arc colouring, arc animation and the solar terminator.

Preferences are stored in `data/settings.json` and survive a restart. That
file is not tracked by git, since it belongs to the installation rather than
to the project.

## Installation

Python 3.11 or newer. Flask is the only runtime dependency.

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

## Running

```bash
./start.sh
```

or directly:

```bash
python processor.py
```

Then open <http://localhost:5000>.

On Windows with WSL, a one-click launcher is a short batch file. It is not
tracked here because the distro name and checkout path are machine-specific —
save this as `start.bat` in the repository root and adjust the two variables:

```bat
@echo off
set FT_DISTRO=Ubuntu
set FT_DIR=~/github/Flight-Tracker
start /min wsl.exe -d %FT_DISTRO% --cd ~ -e bash -lic "cd %FT_DIR% && ./start.sh"
timeout /t 5 /nobreak > NUL
start http://localhost:5000
```

### Configuration

All optional, all environment variables:

| Variable | Default | What it does |
|---|---|---|
| `FLIGHT_TRACKER_PORT` | `5000` | Port to listen on |
| `FLIGHT_TRACKER_HOST` | `127.0.0.1` | Bind address. Changing it exposes the flight log to the local network. |
| `FLIGHT_TRACKER_HISTORY` | `./flight_history.json` | Where flights are stored |
| `FLIGHT_TRACKER_DATA` | `./data` | Where cached datasets and settings live |
| `FLIGHT_TRACKER_OFFLINE` | unset | Never download anything; run from the caches only |
| `FLASK_DEBUG` | unset | Enables the Werkzeug debugger, which allows arbitrary code execution. Leave it off outside development. |

### Where the data lives

Flights are stored in `flight_history.json` next to the app, as plain JSON that
can be read and edited by hand. Only entered fields are persisted; distance,
duration, carbon, country, continent, aircraft type and seat position are
derived when the file is read. A correction to the country table or the carbon
factors therefore applies to the whole history at once, with no migration.

**`flight_history.json` is deliberately not tracked by git** — it is personal
data. `flight_history.example.json` shows the shape. Use Export to back it up.

## Development

```bash
./.venv/bin/pip install -r requirements-dev.txt
./.venv/bin/pytest           # 230 tests, no network needed
node --test tests/js/        # 26 frontend logic tests
./.venv/bin/ruff check .
```

### Layout

```
processor.py             entry point
flight_tracker/
  app.py                 Flask routes
  config.py              paths and runtime configuration, all overridable
  datasets.py            download and cache the upstream datasets
  airports.py            OpenFlights database, indexed for lookup and search
  countries.py           ISO codes and continents (generated; see tools/)
  aircraft.py            canonical types, aliases and cabin layouts
  geo.py                 great-circle distance, spherical midpoints, crossings
  timeutil.py            local times, real durations, timezone shift
  estimates.py           block-time and carbon models
  flights.py             the record: what is stored, what is derived
  stats.py               every statistic, computed from a whole history
  storage.py             atomic writes, backups, schema migration
  importer.py            bulk import with per-row reporting
  exporters.py           JSON, CSV, GPX, KML
  settings.py            user preferences
static/
  css/app.css            design tokens and layout
  js/                    ES modules, one concern each
  vendor/                globe.gl, Chart.js and Earth textures, pinned
templates/index.html     structure only
tools/gen_countries.py   regenerates countries.py from the source datasets
```

### Notes on the models

**Distance** is the great circle between airport coordinates, which understates
the track actually flown; the routing allowance in Settings pads it.

**Duration** is measured from entered times where available. Otherwise it is
estimated from distance using a speed curve calibrated against published
schedules — within about twenty minutes on the legs it was fitted to, and
better than a flat average because a short hop spends most of its time climbing
and descending.

**Carbon** uses the DEFRA per-passenger conversion factors, banded by haul and
cabin and including the radiative-forcing uplift for emissions at altitude.
They are estimates for a typical flight on that sector, not a measurement of
any particular one.

**Seat position** comes from the seat letter interpreted against the aircraft's
cabin layout. Airlines do reconfigure cabins, so treat it as a good guess; the
statistics panel reports how many seats had to assume a layout.

**Continents** come from an ISO country table rather than from timezone names,
which is what makes North and South America distinct and keeps oceans from
counting as continents. The table takes a position on countries that straddle
a boundary — Cyprus is listed as Europe and Turkey as Asia — and
`flight_tracker/countries.py` is the single place to change it.

**Colour on the globe** follows role rather than palette order: white is
movement (the route arcs), blue is places (airport dots, visited countries, the
interface accent), and amber is reserved for the solar terminator.

## Tech stack

- **Backend**: Python, Flask, standard library only beyond that.
- **Frontend**: HTML, CSS and ES modules. No build step.
- **Libraries**: globe.gl (Three.js) and Chart.js, vendored.
- **Data**: OpenFlights airports, Natural Earth country borders.

See [NOTICE.md](NOTICE.md) for data and library licences.

## Licence

[MIT](LICENSE).
