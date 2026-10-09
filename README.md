# Personal 3D Flight Tracker

Log the flights you have taken and see them on an interactive 3D globe, with
statistics derived from the log.

![The globe with flight arcs and visited countries](preview_globe.jpg)

![The statistics dashboard](preview_globe_stats.jpg)

> The screenshots above are from the previous version and do not yet show the
> timeline scrubber, settings tab or the current charts.

## Features

### Globe
- **Flight arcs** over NASA Blue Marble imagery, with a starfield, topographic
  bump mapping and an atmosphere glow. Repeated routes stack vertically.
- **A timeline scrubber.** Drag through your history by date, or press play and
  watch the network build up from your first flight to your last.
- **Colour arcs by what you care about** — times flown, haul length, cabin,
  airline or manufacturer — with a legend that follows your choice.
- **Visited-country shading**, matched by ISO country code.
- **Solar terminator**, so you can see where it is currently day and night.
- **Four Earth textures** (Blue Marble, night lights, daylight, dark).
- **Click an arc** to select that flight, or an airport dot to fly to it.
- **Airport dots** sized by how often you pass through, with IATA labels on the
  ones you use most.
- **Save the current view as a PNG.**

### Statistics
- Distance, time aboard, countries, continents, airports, airlines, aircraft
  types and distinct airframes.
- Records: longest and shortest flight, longest time aboard, most-flown route,
  most-visited airport, highest and lowest airfield, northernmost and
  southernmost point, furthest from home, longest gap, longest monthly streak,
  hemispheres reached.
- Charts: distance by year (including the years you did not fly), cumulative
  distance, flights by month and weekday, departure time of day, busiest
  airports split into departures and arrivals, airlines, aircraft families,
  manufacturers, cabin, window/middle/aisle, haul and carbon by year.
- Fun scale: how many times around the Earth, and how far towards the Moon.
- Every chart has a data table beneath it.
- A **"gaps in the data"** panel that says which statistics are incomplete and
  which field would fill them in.

### Logging a flight
- **Live route preview**: distance, estimated block time, carbon and timezone
  shift appear as you type, so a mistyped IATA code is obvious at once.
- **Real durations.** Enter the local departure and arrival times from your
  ticket and the duration is measured rather than estimated, with the arrival
  date inferred (including across the date line) and the timezone shift
  computed with daylight saving applied for that date.
- **Aircraft are canonicalised**: `738`, `B738` and `Boeing 737-800` all become
  one type, and variants roll up into families so an A320neo and an A321 both
  count towards the A320 family.
- **Seat position from the actual cabin layout** of the aircraft you flew —
  window, middle or aisle, left or right, fore, mid or aft.
- Fields: flight number, date, route, times, airline, aircraft, registration,
  seat, cabin, fare class, status (completed/cancelled/diverted), delay,
  purpose and free-text notes.
- Duplicate detection, full edit and delete, and **undo for both**.
- Autocomplete across the whole OpenFlights database, plus suggestions drawn
  from the airlines, aircraft and registrations you have already logged.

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
circles, globe texture, arc colouring and the solar terminator.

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

On Windows with WSL, a one-click launcher is a two-line batch file. It is not
tracked here because the distro name and checkout path are specific to your
machine — save this as `start.bat` in the repository root and adjust the two
variables:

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
| `FLIGHT_TRACKER_HOST` | `127.0.0.1` | Bind address. Only change this if you understand that it exposes your flight history to your network. |
| `FLIGHT_TRACKER_HISTORY` | `./flight_history.json` | Where your flights are stored |
| `FLIGHT_TRACKER_DATA` | `./data` | Where cached datasets and settings live |
| `FLIGHT_TRACKER_OFFLINE` | unset | Never download anything; run from the caches only |
| `FLASK_DEBUG` | unset | Enables the Werkzeug debugger. It allows arbitrary code execution, so leave it off unless you are developing. |

### Your data

Flights live in `flight_history.json` next to the app, as plain JSON you can
read and edit. Only the fields you entered are stored; distance, duration,
carbon, countries, continents and seat position are derived when the file is
read. That means a correction to the country table or the carbon factors
applies to your whole history at once, with no migration.

**`flight_history.json` is deliberately not tracked by git** — it is personal
data. `flight_history.example.json` shows the shape. Use Export to back it up.

## Development

```bash
./.venv/bin/pip install -r requirements-dev.txt
./.venv/bin/pytest           # 230 tests, no network needed
node --test tests/js/        # 15 frontend logic tests
./.venv/bin/ruff check .
```

### Layout

```
processor.py             entry point
flight_tracker/
  app.py                 Flask routes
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
the track actually flown; the routing allowance in Settings lets you pad it.

**Duration** is measured from your times when you enter them. Otherwise it is
estimated from distance using a speed curve calibrated against published
schedules — within about twenty minutes on the legs it was fitted to, and
better than a flat average because a short hop spends most of its time climbing
and descending.

**Carbon** uses the DEFRA per-passenger conversion factors, banded by haul and
cabin and including the radiative-forcing uplift for emissions at altitude.
They are estimates for a typical flight, not a measurement of yours.

**Seat position** comes from the seat letter interpreted against the aircraft's
cabin layout. Airlines do reconfigure cabins, so treat it as a good guess; the
statistics panel says how many seats had to assume a layout.

**Continents** come from an ISO country table, not from timezone names. Cyprus
is listed as Europe and Turkey as Asia; if you disagree, `flight_tracker/
countries.py` is the single place to change it.

## Tech stack

- **Backend**: Python, Flask, standard library only beyond that.
- **Frontend**: HTML, CSS and ES modules. No build step.
- **Libraries**: globe.gl (Three.js) and Chart.js, vendored.
- **Data**: OpenFlights airports, Natural Earth country borders.

See [NOTICE.md](NOTICE.md) for data and library licences.

## Licence

[MIT](LICENSE).
