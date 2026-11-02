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
import { AIRPORT_DOT, CABIN, HAUL, MANUFACTURER, OTHER, ROUTE_DIM, ROUTE_HUE,
         forNames } from './palette.js';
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

/**
 * Dash presets. `length` and `gap` are fractions of the arc, `time` is the
 * milliseconds for the dash to travel its whole length, and `stagger` gives
 * each arc a random start so they do not draw in together.
 */
const ARC_ANIMATIONS = {
    off: { length: 1, gap: 0, time: 0, stagger: false },
    // A long dash with a narrow gap: the route stays a continuous line and a
    // single gap glides along it over nine seconds.
    slow: { length: 0.85, gap: 0.09, time: 9000, stagger: true },
    // The original pace.
    normal: { length: 0.4, gap: 0.15, time: 3000, stagger: true },
};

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
        this.selectedRoute = null;
        this.showTerminator = true;
        this.arcAnimation = 'slow';
        this.legendTarget = null;
        // Arc objects are reused across renders, keyed by route+category.
        // globe.gl tracks arcs by object identity, so handing it fresh
        // objects every render made it tear down and re-animate every arc --
        // visible as constant churn while dragging the timeline. Reusing the
        // objects turns the same update into a smooth width tween.
        this.arcCache = new Map();

        this.globe = Globe({
            // Needed for "Save image": a WebGL canvas is cleared after
            // presenting unless the drawing buffer is preserved.
            rendererConfig: { preserveDrawingBuffer: true, antialias: true },
        })(mount)
            .backgroundImageUrl(BACKGROUND)
            .showAtmosphere(true)
            .atmosphereAltitude(0.18)
            .arcStroke((d) => this.strokeOf(d))
            .arcAltitude((d) => d.altitude)
            .arcColor((d) => this.paintOf(d))
            .arcLabel((d) => this.arcTooltip(d))
            .arcsTransitionDuration(380)
            .onArcClick((d) => this.onArcClick && this.onArcClick(d))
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
        // Set the dash state explicitly rather than inheriting library
        // defaults, so the arcs are definitively solid before settings load.
        this.setArcAnimation('slow');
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
        if (mode === this.colorMode) return;
        this.colorMode = mode;
        // Cache keys embed the colour category, so they are meaningless
        // across a mode change.
        this.arcCache.clear();
        this.render();
    }

    /**
     * How the arcs animate: "off", "slow" or "normal".
     *
     * The dash is driven by two shader terms. `dashTranslate` advances with
     * time, and the fragment shader discards everything before `dashOffset`
     * (`if (vRelDistance < dashOffset) discard`). A random dashOffset per arc
     * therefore makes each route *draw itself in* from its origin, staggered,
     * before settling into a travelling dash -- which is the effect worth
     * keeping.
     *
     * That also means the random offset is only safe while the animation
     * runs. With no animation to advance dashTranslate past it, the offset
     * truncates every arc at a fixed random point and leaves routes starting
     * in mid-ocean, so "off" must reset it to 0.
     *
     * "slow" uses a longer dash than the original, so a route still reads as
     * one continuous line with a gap gliding along it rather than flickering.
     */
    setArcAnimation(mode) {
        this.arcAnimation = ARC_ANIMATIONS[mode] ? mode : 'slow';
        const preset = ARC_ANIMATIONS[this.arcAnimation];
        this.globe
            .arcDashLength(preset.length)
            .arcDashGap(preset.gap)
            .arcDashInitialGap(preset.stagger ? () => Math.random() : 0)
            .arcDashAnimateTime(preset.time);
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

    /**
     * Highlight the route a flight belongs to, dimming the others.
     *
     * Selection works per route rather than per flight now that one arc
     * stands for every crossing of it.
     */
    select(flightId) {
        const flight = this.flights.find((item) => item.id === flightId);
        this.selectedRoute = flight
            ? [flight.dep_iata, flight.dest_iata].sort().join('-') : null;
        // Re-applying the accessors is what makes globe.gl pick up a change.
        this.globe
            .arcStroke((d) => this.strokeOf(d))
            .arcColor((d) => this.paintOf(d));
    }

    clearSelection() {
        this.selectedRoute = null;
        this.globe
            .arcStroke((d) => this.strokeOf(d))
            .arcColor((d) => this.paintOf(d));
    }

    isSelected(arc) {
        return this.selectedRoute !== null && arc.route === this.selectedRoute;
    }

    strokeOf(arc) {
        return this.isSelected(arc) ? Math.min(2, arc.stroke * 1.7) : arc.stroke;
    }

    /** Full colour for the selected route, a dim wash for the rest. */
    paintOf(arc) {
        if (this.selectedRoute === null || this.isSelected(arc)) return arc.color;
        return this.colorMode === 'frequency' ? ROUTE_DIM : withAlpha(arc.color, 0.2);
    }

    // --- colour and grouping ---------------------------------------------

    /**
     * The category a flight belongs to under the current colour mode.
     *
     * Arcs are aggregated per route *and* per category, so colour keeps its
     * meaning: a route flown by two airlines becomes two arcs in airline
     * mode, but a single arc when colouring by frequency.
     */
    colorGroupOf(flight) {
        switch (this.colorMode) {
            case 'haul': return titleCase(flight.haul);
            case 'cabin': return flight.cabin || 'Not recorded';
            case 'manufacturer': return flight.aircraft_manufacturer || 'Unknown';
            case 'airline': return flight.airline || 'Unknown';
            case 'frequency':
            default: return '';
        }
    }

    colorOf(category) {
        switch (this.colorMode) {
            case 'haul': return HAUL[category] || ROUTE_HUE;
            case 'cabin': return CABIN[category] || OTHER;
            case 'manufacturer': return MANUFACTURER[category] || MANUFACTURER.Unknown;
            case 'airline': return this.airlineColors.get(category) || OTHER;
            case 'frequency':
            default:
                // Width alone carries how often a route was flown, so the
                // frequency view needs just one hue.
                return ROUTE_HUE;
        }
    }

    /**
     * Stroke width for a route flown `count` times.
     *
     * This is the change that makes a repetitive history readable. Nine
     * separate arcs used to be stacked for ATH-FCO, the ninth sitting at
     * altitude 0.54 over an 1,086 km hop; now one arc carries the count in
     * its width. Square-rooted so a route flown nine times reads as clearly
     * busier than one flown twice without becoming a ribbon.
     */
    static strokeFor(count) {
        return Math.min(1.5, 0.3 + Math.sqrt(Math.max(count, 1) - 1) * 0.32);
    }

    /**
     * Arc height from the distance it spans, not from how many times it was
     * flown. A short hop stays low and a long haul climbs, which is how a
     * flight map is expected to look; the old altitude-per-repeat rule made
     * frequency and geometry fight each other.
     */
    static altitudeFor(distanceKm, offsetIndex = 0) {
        const span = Math.min((distanceKm || 0) / 18000, 1);
        return 0.1 + span * 0.38 + offsetIndex * 0.045;
    }

    /** How many times the most-flown visible route has been flown. */
    maxRepeat() {
        return this.arcs && this.arcs.length
            ? Math.max(...this.arcs.map((arc) => arc.count)) : 0;
    }

    // --- legend ----------------------------------------------------------

    /** Colour swatches for the current mode; empty in frequency mode. */
    colorLegend() {
        const present = (test) => this.visibleFlights.some(test);
        switch (this.colorMode) {
            case 'haul':
                return Object.entries(HAUL)
                    .filter(([name]) => present((f) => titleCase(f.haul) === name))
                    .map(([name, color]) => ({ name, color }));
            case 'cabin':
                return Object.entries(CABIN)
                    .filter(([name]) => present((f) => f.cabin === name))
                    .map(([name, color]) => ({ name, color }));
            case 'manufacturer':
                return Object.entries(MANUFACTURER)
                    .filter(([name]) => present(
                        (f) => (f.aircraft_manufacturer || 'Unknown') === name))
                    .map(([name, color]) => ({ name, color }));
            case 'airline':
                return [...this.airlineColors.entries()]
                    .filter(([name]) => present((f) => f.airline === name))
                    .map(([name, color]) => ({ name, color }));
            case 'frequency':
            default:
                return [];
        }
    }

    /**
     * Width samples for the "times flown" scale, labelled with the real
     * counts in the data rather than invented buckets.
     */
    widthLegend() {
        const max = this.maxRepeat();
        if (max < 2) return [];
        const counts = max >= 5 ? [1, Math.ceil(max / 2), max] : [1, max];
        return [...new Set(counts)].map((count) => ({
            count,
            width: FlightGlobe.strokeFor(count),
        }));
    }

    renderLegend() {
        if (!this.legendTarget) return;
        const titles = {
            frequency: 'Routes', haul: 'Haul', cabin: 'Cabin',
            airline: 'Airline', manufacturer: 'Manufacturer',
        };
        const colors = this.colorLegend();
        const widths = this.widthLegend();
        if (!colors.length && !widths.length) {
            this.legendTarget.classList.add('hidden');
            return;
        }
        this.legendTarget.classList.remove('hidden');

        const colorRows = colors.length ? `
            <div class="arc-legend-title">${esc(titles[this.colorMode] || '')}</div>
            ${colors.map((entry) => `
                <div class="arc-legend-row">
                    <span class="arc-legend-swatch"
                          style="background:${esc(entry.color)}"></span>
                    <span>${esc(entry.name)}</span>
                </div>`).join('')}` : '';

        const widthRows = widths.length ? `
            <div class="arc-legend-title${colors.length ? ' arc-legend-title-gap' : ''}">
                Times flown</div>
            ${widths.map((entry) => `
                <div class="arc-legend-row">
                    <span class="arc-legend-swatch"
                          style="background:${esc(colors.length ? OTHER : ROUTE_HUE)};
                                 height:${(entry.width * 2.6).toFixed(1)}px"></span>
                    <span>${entry.count}${entry.count === this.maxRepeat()
                        && this.maxRepeat() > 1 ? '' : ''}&times;</span>
                </div>`).join('')}` : '';

        this.legendTarget.innerHTML = colorRows + widthRows;
    }

    // --- rendering -------------------------------------------------------

    render() {
        const flights = this.visibleFlights;

        // Airlines get a fixed colour order by first appearance across the
        // whole history, so filtering the timeline never repaints a survivor.
        const airlineNames = [...new Set(this.flights.map((f) => f.airline)
            .filter(Boolean))].sort();
        this.airlineColors = forNames(airlineNames);

        // --- aggregate flights into one arc per route per colour category ---
        const groups = aggregateRoutes(flights, (flight) => this.colorGroupOf(flight));
        const arcs = groups.map((group) => {
            const computed = {
                ...group,
                stroke: FlightGlobe.strokeFor(group.count),
                altitude: FlightGlobe.altitudeFor(group.distance_km, group.offsetIndex),
                color: this.colorOf(group.category),
            };
            // Reuse the existing object for this route so globe.gl updates it
            // rather than replacing it.
            const existing = this.arcCache.get(group.key);
            if (existing) {
                Object.assign(existing, computed);
                return existing;
            }
            this.arcCache.set(group.key, computed);
            return computed;
        });
        // The cache is deliberately not pruned per render. A route that
        // scrolls out of the timeline window and back again keeps its object,
        // so dragging the scrubber tweens the arcs instead of rebuilding
        // them. Keys are route+category, so the set is bounded by the history
        // itself; setColorMode clears it when the key shape changes.
        // Thin arcs drawn last so a busy route never hides a one-off.
        arcs.sort((a, b) => b.count - a.count);
        this.arcs = arcs;

        const airports = new Map();
        flights.forEach((flight) => {
            addAirport(airports, flight, 'dep');
            addAirport(airports, flight, 'dest');
        });
        const ranked = [...airports.values()].sort((a, b) => b.visits - a.visits);
        const points = ranked.map((airport) => ({
            ...airport,
            radius: 0.17 + Math.sqrt(airport.visits) * 0.11,
            ringMax: 1.1 + Math.min(airport.visits, 8) * 0.22,
            labelSize: 0.38 + Math.min(airport.visits, 10) * 0.035,
            color: AIRPORT_DOT,
        }));

        // Ring only the hubs. Pulsing every airport at once was noise; the
        // rings are there to pick out where you actually base yourself.
        const hubs = points.filter((point) => point.visits > 1).slice(0, 3);

        // Only label the airports you actually use, or a busy map becomes
        // unreadable at low zoom.
        const labelled = points.slice(0, 24);

        this.globe
            .arcsData(arcs)
            .pointsData(points)
            .ringsData(hubs)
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

    /** Frame an aggregated route arc, using its flights' stored midpoint. */
    focusRoute(arc) {
        const sample = (arc.flights || []).find((f) => f.midLat != null);
        if (!sample) return;
        const altitude = Math.min(2.5, Math.max(0.6, arc.distance_km / 6000));
        this.globe.pointOfView(
            { lat: sample.midLat, lng: sample.midLng, altitude }, 900);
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

    /** One arc can stand for many flights, so the tooltip summarises them. */
    arcTooltip(arc) {
        const head = `<b>${esc(arc.routeLabel)}</b>`
            + (arc.category ? ` &middot; ${esc(arc.category)}` : '');
        const meta = [
            `${number(arc.count)} ${arc.count === 1 ? 'flight' : 'flights'}`,
            distance(arc.distance_km),
        ];
        if (arc.count > 1) {
            meta.push(`${distance(arc.distance_km * arc.count)} total`);
        }
        const dates = arc.flights.map((f) => f.date).filter(Boolean).sort();
        const when = dates.length > 1
            ? `${dates[0]} &ndash; ${dates[dates.length - 1]}`
            : (dates[0] || '');

        const recent = arc.flights
            .slice()
            .sort((a, b) => (b.date || '').localeCompare(a.date || ''))
            .slice(0, 4)
            .map((f) => `${esc(f.flight_no || '\u2014')} ${esc(f.date)}`
                + (f.airline ? ` &middot; ${esc(f.airline)}` : ''));
        const more = arc.count > recent.length
            ? `<div style="opacity:.6">and ${arc.count - recent.length} more</div>` : '';

        return `${head}<br>${meta.join(' &middot; ')}`
            + (when ? `<br><span style="opacity:.7">${when}</span>` : '')
            + `<div style="margin-top:4px">${recent.join('<br>')}</div>${more}`;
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

/**
 * Collapse flights into one entry per route per colour category.
 *
 * A history is usually dominated by a handful of routes -- 9 of 25 flights on
 * ATH-FCO in the author's case -- and drawing one arc per flight stacked them
 * into an unreadable fan. Grouping by route *and* category keeps colour
 * meaningful: colouring by airline splits a shared route back into one arc
 * per carrier, while the default frequency view leaves it as one.
 *
 * `offsetIndex` counts the categories already seen on the same route, so
 * sibling arcs can be nudged apart instead of drawn on top of each other.
 */
export function aggregateRoutes(flights, categoryOf = () => '') {
    const groups = new Map();
    flights.forEach((flight) => {
        const pair = [flight.dep_iata, flight.dest_iata].sort();
        const route = pair.join('-');
        const category = categoryOf(flight) || '';
        const key = `${route}|${category}`;
        let group = groups.get(key);
        if (!group) {
            group = {
                key,
                route,
                routeLabel: pair.join(' \u2194 '),
                category,
                count: 0,
                ids: [],
                flights: [],
                // Drawn from the first flight seen, so the arc follows a
                // consistent direction even though the route is unordered.
                startLat: flight.startLat,
                startLng: flight.startLng,
                endLat: flight.endLat,
                endLng: flight.endLng,
                distance_km: flight.distance_km,
            };
            groups.set(key, group);
        }
        group.count += 1;
        group.ids.push(flight.id);
        group.flights.push(flight);
    });

    const perRoute = new Map();
    return [...groups.values()].map((group) => {
        const offsetIndex = perRoute.get(group.route) || 0;
        perRoute.set(group.route, offsetIndex + 1);
        return { ...group, offsetIndex };
    });
}

/** Add an alpha channel to a #rrggbb colour. */
function withAlpha(hex, alpha) {
    const value = String(hex || '').replace('#', '');
    if (value.length !== 6) return hex;
    const [r, g, b] = [0, 2, 4].map((i) => parseInt(value.slice(i, i + 2), 16));
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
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
