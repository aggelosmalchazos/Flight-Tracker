/**
 * The globe: arcs, airports, visited-country choropleth and solar terminator.
 *
 * Fixes carried over from the previous version:
 *  - Textures and the globe.gl library are served locally, so the page works
 *    with no network. They used to come from unpkg on every load, which made
 *    the README's "offline-friendly" claim untrue.
 *  - The camera uses a real spherical midpoint; averaging lat/lng put the
 *    midpoint of LAX-NRT over Africa.
 *  - Arcs draw from the shared palette, so a colour means the same thing on
 *    the globe as it does in the charts.
 *  - Countries are matched by ISO code rather than by trying six name
 *    properties against a hand-maintained alias table.
 */
import { CABIN, FREQUENCY_RAMP, HAUL, MANUFACTURER, forNames } from './palette.js';
import { distance, esc, number } from './format.js';

const TEXTURES = {
    'blue-marble': {
        globe: '/static/vendor/textures/earth-blue-marble.jpg',
        bump: '/static/vendor/textures/earth-topology.png',
        atmosphere: '#3a6ea5',
    },
    night: {
        globe: '/static/vendor/textures/earth-night.jpg',
        bump: '/static/vendor/textures/earth-topology.png',
        atmosphere: '#2b4c6f',
    },
    topology: {
        globe: '/static/vendor/textures/earth-day.jpg',
        bump: '/static/vendor/textures/earth-topology.png',
        atmosphere: '#3a6ea5',
    },
    dark: {
        globe: '/static/vendor/textures/earth-dark.jpg',
        bump: '/static/vendor/textures/earth-topology.png',
        atmosphere: '#1d3448',
    },
};

const BACKGROUND = '/static/vendor/textures/night-sky.png';

/** Natural Earth leaves ISO_A2 as "-99" on a handful of features. */
const ISO_FIXUPS = {
    France: 'FR', Norway: 'NO', 'Northern Cyprus': 'CY', Somaliland: 'SO',
    Kosovo: 'XK',
};

export class FlightGlobe {
    constructor(mount, { onArcClick, onAirportClick } = {}) {
        this.mount = mount;
        this.onArcClick = onArcClick;
        this.onAirportClick = onAirportClick;
        this.flights = [];
        this.visibleFlights = [];
        this.countriesGeo = null;
        this.visitedIso = new Set();
        this.colorMode = 'frequency';
        this.selectedId = null;
        this.showTerminator = true;
        this.legendTarget = null;

        this.globe = Globe({
            // Needed for "Save image": a WebGL canvas is cleared after
            // presenting unless the drawing buffer is preserved.
            rendererConfig: { preserveDrawingBuffer: true, antialias: true },
        })(mount)
            .backgroundImageUrl(BACKGROUND)
            .showAtmosphere(true)
            .atmosphereAltitude(0.18)
            .arcDashLength(0.4)
            .arcDashGap(0.15)
            .arcDashInitialGap(() => Math.random())
            .arcDashAnimateTime(3000)
            .arcStroke((d) => (d.id === this.selectedId ? 0.9 : 0.42))
            .arcAltitude((d) => d.arcAlt)
            .arcColor((d) => d.color)
            .arcLabel((d) => this.arcTooltip(d))
            .onArcClick((d) => this.onArcClick && this.onArcClick(d.id))
            .pointColor((d) => d.color)
            .pointAltitude(0)
            .pointRadius((d) => d.radius)
            .pointLabel((d) => this.airportTooltip(d))
            .onPointClick((d) => this.onAirportClick && this.onAirportClick(d.iata))
            .ringColor(() => (t) => `rgba(57, 135, 229, ${1 - t})`)
            .ringMaxRadius((d) => d.ringMax)
            .ringPropagationSpeed(1.4)
            .ringRepeatPeriod(2200)
            .labelText((d) => d.iata)
            .labelSize((d) => d.labelSize)
            .labelDotRadius(0)
            .labelColor(() => 'rgba(255, 255, 255, 0.82)')
            .labelResolution(2)
            .labelAltitude(0.008)
            .pathColor(() => 'rgba(250, 178, 25, 0.55)')
            .pathStroke(1.4)
            .pathPointLat((p) => p[0])
            .pathPointLng((p) => p[1])
            .pathLabel('Solar terminator -- daylight on one side, night on the other');

        this.setTexture('blue-marble');
        this.resize();
        window.addEventListener('resize', () => this.resize());
    }

    onReady(callback) {
        this.globe.onGlobeReady(callback);
        return this;
    }

    resize() {
        const rect = this.mount.getBoundingClientRect();
        this.globe.width(rect.width || window.innerWidth);
        this.globe.height(rect.height || window.innerHeight);
    }

    setTexture(name) {
        const texture = TEXTURES[name] || TEXTURES['blue-marble'];
        this.globe
            .globeImageUrl(texture.globe)
            .bumpImageUrl(texture.bump)
            .atmosphereColor(texture.atmosphere);
    }

    setColorMode(mode) {
        this.colorMode = mode;
        this.render();
    }

    setTerminatorVisible(visible) {
        this.showTerminator = visible;
        this.updateTerminator();
    }

    setLegendTarget(element) {
        this.legendTarget = element;
    }

    /** Full data replacement. */
    setFlights(flights) {
        this.flights = flights.filter((f) => f.resolved);
        this.setVisible(this.flights);
    }

    /** Narrow what is drawn without recomputing the dataset (timeline). */
    setVisible(flights) {
        this.visibleFlights = flights;
        this.render();
    }

    select(flightId) {
        this.selectedId = flightId;
        // Re-applying the accessors is what makes globe.gl pick up the change.
        this.globe.arcStroke((d) => (d.id === this.selectedId ? 0.9 : 0.42));
    }

    // --- colour ----------------------------------------------------------

    colorFor(flight, repeatIndex) {
        switch (this.colorMode) {
            case 'haul':
                return HAUL[titleCase(flight.haul)] || FREQUENCY_RAMP[0];
            case 'cabin':
                return CABIN[flight.cabin] || FREQUENCY_RAMP[0];
            case 'manufacturer':
                return MANUFACTURER[flight.aircraft_manufacturer || 'Unknown'] || MANUFACTURER.Unknown;
            case 'airline':
                return this.airlineColors.get(flight.airline) || FREQUENCY_RAMP[0];
            case 'frequency':
            default:
                return FREQUENCY_RAMP[Math.min(repeatIndex, FREQUENCY_RAMP.length - 1)];
        }
    }

    /** How many times the most-repeated visible route has been flown. */
    maxRepeat() {
        const counts = new Map();
        this.visibleFlights.forEach((flight) => {
            const key = [flight.dep_iata, flight.dest_iata].sort().join('-');
            counts.set(key, (counts.get(key) || 0) + 1);
        });
        return counts.size ? Math.max(...counts.values()) : 0;
    }

    legendEntries() {
        switch (this.colorMode) {
            case 'haul':
                return Object.entries(HAUL)
                    .filter(([name]) => this.visibleFlights
                        .some((f) => titleCase(f.haul) === name))
                    .map(([name, color]) => ({ name, color }));
            case 'cabin':
                return Object.entries(CABIN)
                    .filter(([name]) => this.visibleFlights.some((f) => f.cabin === name))
                    .map(([name, color]) => ({ name, color }));
            case 'manufacturer':
                return Object.entries(MANUFACTURER)
                    .filter(([name]) => this.visibleFlights
                        .some((f) => (f.aircraft_manufacturer || 'Unknown') === name))
                    .map(([name, color]) => ({ name, color }));
            case 'airline':
                return [...this.airlineColors.entries()]
                    .filter(([name]) => this.visibleFlights.some((f) => f.airline === name))
                    .map(([name, color]) => ({ name, color }));
            case 'frequency':
            default: {
                const tiers = [
                    { name: 'Flown once', color: FREQUENCY_RAMP[0] },
                    { name: 'Twice', color: FREQUENCY_RAMP[1] },
                    { name: 'Three times or more', color: FREQUENCY_RAMP[2] },
                ];
                return tiers.slice(0, Math.min(3, Math.max(1, this.maxRepeat())));
            }
        }
    }

    renderLegend() {
        if (!this.legendTarget) return;
        const entries = this.legendEntries();
        const titles = {
            frequency: 'Times flown', haul: 'Haul', cabin: 'Cabin',
            airline: 'Airline', manufacturer: 'Manufacturer',
        };
        if (!entries.length) {
            this.legendTarget.classList.add('hidden');
            return;
        }
        this.legendTarget.classList.remove('hidden');
        this.legendTarget.innerHTML =
            `<div class="arc-legend-title">${esc(titles[this.colorMode] || '')}</div>` +
            entries.map((entry) => `
                <div class="arc-legend-row">
                    <span class="arc-legend-swatch" style="background:${esc(entry.color)}"></span>
                    <span>${esc(entry.name)}</span>
                </div>`).join('');
    }

    // --- rendering -------------------------------------------------------

    render() {
        const flights = this.visibleFlights;

        // Airlines get a fixed colour order by first appearance across the
        // whole history, so filtering the timeline never repaints a survivor.
        const airlineNames = [...new Set(this.flights.map((f) => f.airline).filter(Boolean))];
        this.airlineColors = forNames(airlineNames);

        // Stack repeats of the same route, direction-agnostic.
        const routeCounts = new Map();
        const arcs = flights.map((flight) => {
            const key = [flight.dep_iata, flight.dest_iata].sort().join('-');
            const seen = (routeCounts.get(key) || 0) + 1;
            routeCounts.set(key, seen);
            return {
                ...flight,
                arcAlt: 0.1 + (seen - 1) * 0.055,
                color: this.colorFor(flight, seen - 1),
            };
        });

        const airports = new Map();
        flights.forEach((flight) => {
            addAirport(airports, flight, 'dep');
            addAirport(airports, flight, 'dest');
        });
        const points = [...airports.values()].map((airport) => ({
            ...airport,
            radius: 0.17 + Math.sqrt(airport.visits) * 0.11,
            ringMax: 1.1 + Math.min(airport.visits, 8) * 0.22,
            labelSize: 0.38 + Math.min(airport.visits, 10) * 0.035,
            color: 'rgba(255, 255, 255, 0.92)',
        }));

        // Only label the airports you actually use, or a busy map becomes
        // unreadable at low zoom.
        const labelled = points
            .slice()
            .sort((a, b) => b.visits - a.visits)
            .slice(0, 24);

        this.globe
            .arcsData(arcs)
            .pointsData(points)
            .ringsData(points)
            .labelsData(labelled);

        this.refreshChoropleth();
        this.renderLegend();
    }

    // --- choropleth ------------------------------------------------------

    isoOf(feature) {
        const properties = feature.properties || {};
        const iso = properties.ISO_A2;
        if (iso && iso !== '-99') return iso;
        return ISO_FIXUPS[properties.ADMIN] || ISO_FIXUPS[properties.NAME] || '';
    }

    setCountries(geojson) {
        if (!geojson || !geojson.features || !geojson.features.length) return;
        this.countriesGeo = geojson;
        this.globe
            .polygonsData(geojson.features)
            .polygonAltitude(0.004)
            .polygonCapColor((feature) => this.capColor(feature))
            .polygonSideColor(() => 'rgba(0, 0, 0, 0)')
            .polygonStrokeColor((feature) => this.strokeColor(feature))
            .polygonLabel((feature) => this.countryTooltip(feature));
        this.refreshChoropleth();
    }

    capColor(feature) {
        return this.visitedIso.has(this.isoOf(feature))
            ? 'rgba(57, 135, 229, 0.30)' : 'rgba(0, 0, 0, 0)';
    }

    strokeColor(feature) {
        return this.visitedIso.has(this.isoOf(feature))
            ? 'rgba(57, 135, 229, 0.65)' : 'rgba(255, 255, 255, 0.06)';
    }

    countryTooltip(feature) {
        const iso = this.isoOf(feature);
        if (!this.visitedIso.has(iso)) return '';
        const name = (feature.properties || {}).ADMIN || '';
        const count = this.visibleFlights.filter(
            (f) => f.dep_country_iso === iso || f.dest_country_iso === iso).length;
        return `<b>${esc(name)}</b> &#10003;<br>${count} ${count === 1 ? 'flight' : 'flights'}`;
    }

    refreshChoropleth() {
        this.visitedIso = new Set();
        this.visibleFlights.forEach((flight) => {
            if (flight.dep_country_iso) this.visitedIso.add(flight.dep_country_iso);
            if (flight.dest_country_iso) this.visitedIso.add(flight.dest_country_iso);
        });
        if (!this.countriesGeo) return;
        this.globe
            .polygonCapColor((feature) => this.capColor(feature))
            .polygonStrokeColor((feature) => this.strokeColor(feature));
    }

    // --- solar terminator ------------------------------------------------

    updateTerminator(when = new Date()) {
        if (!this.showTerminator) {
            this.globe.pathsData([]);
            return;
        }
        this.globe.pathsData([terminatorPath(when)]);
    }

    // --- camera ----------------------------------------------------------

    focusFlight(flight) {
        if (!flight || !flight.resolved) return;
        // midLat/midLng are the true spherical midpoint, computed server-side.
        const lat = flight.midLat ?? flight.startLat;
        const lng = flight.midLng ?? flight.startLng;
        const altitude = Math.min(2.5, Math.max(0.6, flight.distance_km / 6000));
        this.globe.pointOfView({ lat, lng, altitude }, 900);
    }

    focusAirport(iata) {
        const point = (this.globe.pointsData() || []).find((p) => p.iata === iata);
        if (point) this.globe.pointOfView({ lat: point.lat, lng: point.lng, altitude: 1.1 }, 900);
    }

    fitToData() {
        const points = this.globe.pointsData() || [];
        if (!points.length) return;
        const { lat, lng, spread } = boundingView(points);
        this.globe.pointOfView(
            { lat, lng, altitude: Math.min(2.6, 0.55 + spread / 42) }, 1100);
    }

    /** A PNG of the current view, for sharing. */
    async toPngBlob() {
        const canvas = this.globe.renderer().domElement;
        // Force a fresh draw so the preserved buffer holds the current frame.
        this.globe.renderer().render(this.globe.scene(), this.globe.camera());
        return new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
    }

    // --- tooltips --------------------------------------------------------

    arcTooltip(flight) {
        const bits = [
            `<b>${esc(flight.flight_no || flight.label)}</b>`,
            esc(flight.label),
            distance(flight.distance_km),
        ];
        if (flight.date) bits.push(esc(flight.date));
        if (flight.airline) bits.push(esc(flight.airline));
        if (flight.aircraft_type) bits.push(esc(flight.aircraft_type));
        return `${bits[0]}<br>${bits.slice(1).join(' &middot; ')}`;
    }

    airportTooltip(airport) {
        return `<b>${esc(airport.iata)}</b> ${esc(airport.name)}<br>` +
            `${number(airport.visits)} ${airport.visits === 1 ? 'visit' : 'visits'}` +
            (airport.city ? ` &middot; ${esc(airport.city)}` : '') +
            (airport.elevation_ft != null ? ` &middot; ${number(airport.elevation_ft)} ft` : '');
    }
}

// --- helpers -------------------------------------------------------------

function addAirport(map, flight, side) {
    const iata = flight[`${side}_iata`];
    if (!iata) return;
    const existing = map.get(iata);
    if (existing) {
        existing.visits += 1;
        return;
    }
    map.set(iata, {
        iata,
        lat: side === 'dep' ? flight.startLat : flight.endLat,
        lng: side === 'dep' ? flight.startLng : flight.endLng,
        name: flight[`${side}_name`] || iata,
        city: flight[`${side}_city`] || '',
        elevation_ft: flight[`${side}_elevation_ft`],
        visits: 1,
    });
}

function titleCase(value) {
    return String(value || '').replace(/-/g, ' ')
        .replace(/\b\w/g, (c) => c.toUpperCase());
}

/**
 * Camera target framing a set of points.
 *
 * Longitudes are averaged as unit vectors, so a set either side of the
 * antimeridian frames across the Pacific rather than snapping to the far side
 * of the world -- the bug the old arithmetic mean had.
 */
export function boundingView(points) {
    if (!points.length) return { lat: 0, lng: 0, spread: 180 };
    const lat = points.reduce((sum, p) => sum + p.lat, 0) / points.length;
    const x = points.reduce((sum, p) => sum + Math.cos(p.lng * Math.PI / 180), 0) / points.length;
    const y = points.reduce((sum, p) => sum + Math.sin(p.lng * Math.PI / 180), 0) / points.length;
    const lng = (x || y) ? Math.atan2(y, x) * 180 / Math.PI : 0;
    const wrap = (value) => ((value + 180) % 360 + 360) % 360 - 180;
    const spread = Math.max(
        ...points.map((p) => Math.abs(p.lat - lat)),
        ...points.map((p) => Math.abs(wrap(p.lng - lng))),
        4,
    );
    return { lat, lng: wrap(lng), spread };
}

/**
 * Low-precision solar position: the latitude and longitude of the point
 * directly beneath the sun. Accurate to a fraction of a degree, which is far
 * finer than the width of the line we draw from it, and needs no ephemeris.
 */
export function subsolarPoint(when = new Date()) {
    const rad = Math.PI / 180;
    const julianDays = (when.getTime() / 86400000) + 2440587.5 - 2451545.0;
    const meanLongitude = (280.460 + 0.9856474 * julianDays) % 360;
    const meanAnomaly = ((357.528 + 0.9856003 * julianDays) % 360) * rad;
    const eclipticLongitude = (meanLongitude
        + 1.915 * Math.sin(meanAnomaly)
        + 0.020 * Math.sin(2 * meanAnomaly)) * rad;
    const obliquity = (23.439 - 0.0000004 * julianDays) * rad;

    const declination = Math.asin(Math.sin(obliquity) * Math.sin(eclipticLongitude));
    let rightAscension = Math.atan2(
        Math.cos(obliquity) * Math.sin(eclipticLongitude),
        Math.cos(eclipticLongitude)) / rad;
    rightAscension = (rightAscension + 360) % 360;

    const greenwichSiderealTime = (18.697374558 + 24.06570982441908 * julianDays) % 24;
    const lng = (((rightAscension - greenwichSiderealTime * 15) % 360) + 540) % 360 - 180;
    return { lat: declination / rad, lng, declination };
}

/**
 * The great circle where the sun sits on the horizon: every point exactly 90
 * degrees of arc from the subsolar point. Daylight lies on one side of it.
 */
export function terminatorPath(when = new Date()) {
    const rad = Math.PI / 180;
    const { lng: subsolarLng, declination } = subsolarPoint(when);
    const path = [];
    // Destination point at angular distance 90 degrees on bearing `bearing`:
    //   lat2 = asin(cos(declination) * cos(bearing))
    //   lng2 = lng1 + atan2(sin(bearing) * cos(declination),
    //                       -sin(declination) * sin(lat2))
    for (let bearing = 0; bearing <= 360; bearing += 2) {
        const theta = bearing * rad;
        const lat2 = Math.asin(Math.cos(declination) * Math.cos(theta));
        const lng2 = subsolarLng + Math.atan2(
            Math.sin(theta) * Math.cos(declination),
            -Math.sin(declination) * Math.sin(lat2)) / rad;
        path.push([lat2 / rad, (((lng2 % 360) + 540) % 360) - 180]);
    }
    return path;
}
