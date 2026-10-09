# Third-party data and software

## Data

**OpenFlights airport database** — `data/airports.dat`
Source: <https://github.com/jpatokal/openflights>
Licensed under the [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
Contents are licensed under the Database Contents License.
Downloaded and cached on first run; not redistributed in this repository.

**Natural Earth admin-0 countries (1:110m)** — `data/countries.geojson`
Source: <https://www.naturalearthdata.com/> via
[globe.gl's example datasets](https://github.com/vasturiano/globe.gl).
Natural Earth raster and vector map data is in the **public domain**.
Downloaded and cached on first run; not redistributed in this repository.

**Earth textures** — `static/vendor/textures/`
From [three-globe](https://github.com/vasturiano/three-globe) (MIT), which
derives them from NASA Visible Earth / Blue Marble imagery. NASA imagery is
generally free of copyright restrictions; see
<https://visibleearth.nasa.gov/image-use-policy>.

## Software bundled in `static/vendor/`

| Library | Version | Licence |
|---|---|---|
| [globe.gl](https://github.com/vasturiano/globe.gl) | 2.46.2 | MIT |
| [Chart.js](https://www.chartjs.org/) | 4.4.7 | MIT |

Both are vendored rather than loaded from a CDN so the application runs with
no network connection and so an upstream release cannot change its behaviour
without a deliberate update here.

## Emissions factors

Carbon estimates use the UK Department for Environment, Food and Rural Affairs
(DEFRA) greenhouse gas conversion factors for business air travel, which
include the radiative-forcing uplift for emissions at altitude. They are
per-passenger estimates banded by haul and cabin, not a measurement of any
particular flight.
