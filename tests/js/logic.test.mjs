/**
 * Node-level tests for the frontend's pure logic.
 *
 * These are the parts that are easy to get wrong and invisible when wrong:
 * the antimeridian-safe camera framing, the solar position, and the
 * formatters. Run with:  node --test tests/js/
 */
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { FlightGlobe, aggregateRoutes, boundingView, subsolarPoint, terminatorPath }
    from '../../static/js/globe.js';
import { AIRPORT_DOT, SERIES, slot, forNames, OTHER, ROUTE_HUE }
    from '../../static/js/palette.js';
import { distance, duration, setUnits, totalDuration, esc, mass } from '../../static/js/format.js';

const LAX = { lat: 33.9425, lng: -118.408 };
const NRT = { lat: 35.7647, lng: 140.386 };
const ATH = { lat: 37.9364, lng: 23.9445 };

test('boundingView frames across the antimeridian', () => {
    const { lng } = boundingView([LAX, NRT]);
    // The arithmetic mean is +11 (over Africa); the vector mean is in the Pacific.
    assert.ok(Math.abs(lng) > 150, `expected a Pacific longitude, got ${lng}`);
    assert.ok(lng < 0);
});

test('boundingView agrees with the server implementation', () => {
    // Cross-checked against flight_tracker.geo.bounding_view on the same
    // input; the two agree to six decimal places.
    const { lat, lng, spread } = boundingView([LAX, NRT]);
    assert.ok(Math.abs(lat - 34.8536) < 1e-4, `lat ${lat}`);
    assert.ok(Math.abs(lng - -169.011) < 1e-3, `lng ${lng}`);
    assert.ok(Math.abs(spread - 50.603) < 1e-3, `spread ${spread}`);
});

test('boundingView handles empty and single-point input', () => {
    assert.deepEqual(boundingView([]), { lat: 0, lng: 0, spread: 180 });
    const single = boundingView([ATH]);
    assert.ok(Math.abs(single.lat - ATH.lat) < 1e-9);
    assert.ok(Math.abs(single.lng - ATH.lng) < 1e-9);
});

test('subsolar latitude tracks the solstices and equinoxes', () => {
    const cases = [
        ['2025-06-21T12:00:00Z', 23.44],   // Tropic of Cancer
        ['2025-12-21T12:00:00Z', -23.44],  // Tropic of Capricorn
        ['2025-03-20T12:00:00Z', 0],
        ['2025-09-22T12:00:00Z', 0],
    ];
    for (const [iso, expected] of cases) {
        const { lat } = subsolarPoint(new Date(iso));
        assert.ok(Math.abs(lat - expected) < 0.3,
            `${iso}: expected ~${expected}, got ${lat.toFixed(2)}`);
    }
});

test('subsolar longitude is near Greenwich at noon UTC', () => {
    const { lng } = subsolarPoint(new Date('2025-03-20T12:07:00Z'));
    assert.ok(Math.abs(lng) < 1, `expected near 0, got ${lng.toFixed(2)}`);
});

test('subsolar longitude advances 15 degrees per hour, westward', () => {
    const noon = subsolarPoint(new Date('2025-03-20T12:00:00Z')).lng;
    const later = subsolarPoint(new Date('2025-03-20T15:00:00Z')).lng;
    assert.ok(Math.abs((noon - later) - 45) < 0.5,
        `expected 45 degrees of rotation, got ${(noon - later).toFixed(2)}`);
});

test('the terminator is a closed path spanning both hemispheres', () => {
    const path = terminatorPath(new Date('2025-06-21T12:00:00Z'));
    assert.equal(path.length, 181);
    const lats = path.map((point) => point[0]);
    assert.ok(Math.max(...lats) > 60);
    assert.ok(Math.min(...lats) < -60);
    for (const [lat, lng] of path) {
        assert.ok(lat >= -90 && lat <= 90, `latitude out of range: ${lat}`);
        assert.ok(lng >= -180 && lng <= 180, `longitude out of range: ${lng}`);
    }
});

test('at an equinox the terminator runs pole to pole', () => {
    const path = terminatorPath(new Date('2025-03-20T12:00:00Z'));
    const lats = path.map((point) => point[0]);
    assert.ok(Math.max(...lats) > 89);
    assert.ok(Math.min(...lats) < -89);
});

test('categorical slots never cycle', () => {
    assert.equal(slot(0), SERIES[0]);
    assert.equal(slot(SERIES.length - 1), SERIES[SERIES.length - 1]);
    // A 7th series folds to Other rather than reusing slot 1.
    assert.equal(slot(SERIES.length), OTHER);
    assert.equal(slot(99), OTHER);
});

test('entity colours are stable and Other is reserved', () => {
    const map = forNames(['Aegean', 'Ryanair', 'Other']);
    assert.equal(map.get('Aegean'), SERIES[0]);
    assert.equal(map.get('Ryanair'), SERIES[1]);
    assert.equal(map.get('Other'), OTHER);
});

test('globe colours stay distinct by role', () => {
    // white = movement (arcs), blue = places (dots, country shading).
    // If these ever collide, routes and airports stop reading as separate
    // things on the globe.
    assert.match(ROUTE_HUE, /^#[0-9a-f]{6}$/i);
    assert.match(AIRPORT_DOT, /^#[0-9a-f]{6}$/i);
    assert.notEqual(ROUTE_HUE.toLowerCase(), AIRPORT_DOT.toLowerCase());
    assert.ok(!SERIES.includes(ROUTE_HUE), 'arcs must not reuse a series slot');
});

test('the arc colour is light enough to read over ocean, land and ice', () => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(ROUTE_HUE.slice(i, i + 2), 16));
    const luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    // The previous pale blue sat at 0.67 and washed out against blue ocean.
    assert.ok(luminance > 0.85, `luminance ${luminance.toFixed(2)}`);
});

test('arc width grows with how often a route was flown', () => {
    const widths = [1, 2, 3, 5, 9, 40].map((n) => FlightGlobe.strokeFor(n));
    assert.deepEqual(widths, [...widths].sort((a, b) => a - b));
    // A one-off must stay visible, and a hub route must not become a ribbon.
    assert.ok(widths[0] >= 0.25, `thinnest ${widths[0]}`);
    assert.ok(widths[widths.length - 1] <= 1.6, `thickest ${widths.at(-1)}`);
    // Nine crossings should read as clearly busier than two.
    assert.ok(FlightGlobe.strokeFor(9) > FlightGlobe.strokeFor(2) * 1.5);
});

test('arc altitude follows distance, not repeat count', () => {
    const short = FlightGlobe.altitudeFor(1086);   // ATH-FCO
    const long = FlightGlobe.altitudeFor(9044);    // ATH-SIN
    assert.ok(long > short, 'a long haul should climb higher');
    // The old rule put the 9th ATH-FCO arc at 0.54 over an 1,086 km hop.
    assert.ok(short < 0.2, `short hop altitude ${short}`);
    assert.ok(FlightGlobe.altitudeFor(20000) <= 0.5);
});

test('distance formatting honours the unit setting', () => {
    setUnits('km');
    assert.equal(distance(1904.5), '1,905 km');
    setUnits('mi');
    assert.equal(distance(1609.344), '1,000 mi');
    setUnits('km');
});

test('duration formatting', () => {
    assert.equal(duration(2.9167), '2h 55m');
    assert.equal(duration(2), '2h');
    assert.equal(duration(null), '--');
    assert.equal(totalDuration(55.93), '2d 8h');
});

test('mass formatting switches to tonnes', () => {
    assert.equal(mass(287.6), '288 kg');
    assert.equal(mass(4778.9), '4.78 t');
});

test('esc neutralises HTML', () => {
    assert.equal(esc('<script>x</script>'), '&lt;script&gt;x&lt;/script&gt;');
    assert.equal(esc(null), '');
    assert.equal(esc('Fish & Chips'), 'Fish &amp; Chips');
});


// --- route aggregation ---------------------------------------------------

/** A miniature version of the shape that motivated aggregation. */
const HISTORY = [
    { id: 'a', dep_iata: 'ATH', dest_iata: 'FCO', distance_km: 1086, airline: 'Aegean' },
    { id: 'b', dep_iata: 'FCO', dest_iata: 'ATH', distance_km: 1086, airline: 'Aegean' },
    { id: 'c', dep_iata: 'ATH', dest_iata: 'FCO', distance_km: 1086, airline: 'Ryanair' },
    { id: 'd', dep_iata: 'ATH', dest_iata: 'BCN', distance_km: 1904, airline: 'Aegean' },
];

test('aggregation collapses a route into one arc', () => {
    const arcs = aggregateRoutes(HISTORY);
    assert.equal(arcs.length, 2, 'two distinct routes');
    const athFco = arcs.find((a) => a.route === 'ATH-FCO');
    assert.equal(athFco.count, 3);
    assert.deepEqual(athFco.ids.sort(), ['a', 'b', 'c']);
});

test('aggregation is direction-agnostic', () => {
    // ATH->FCO and FCO->ATH are the same route flown twice.
    const arcs = aggregateRoutes(HISTORY.slice(0, 2));
    assert.equal(arcs.length, 1);
    assert.equal(arcs[0].count, 2);
    assert.equal(arcs[0].routeLabel, 'ATH \u2194 FCO');
});

test('a category splits a shared route and keeps the totals', () => {
    const arcs = aggregateRoutes(HISTORY, (f) => f.airline);
    const athFco = arcs.filter((a) => a.route === 'ATH-FCO');
    assert.equal(athFco.length, 2, 'one arc per carrier');
    assert.equal(athFco.reduce((sum, a) => sum + a.count, 0), 3);
    assert.deepEqual(athFco.map((a) => a.category).sort(), ['Aegean', 'Ryanair']);
});

test('sibling arcs on one route get distinct offsets', () => {
    const arcs = aggregateRoutes(HISTORY, (f) => f.airline);
    const offsets = arcs.filter((a) => a.route === 'ATH-FCO').map((a) => a.offsetIndex);
    assert.deepEqual(offsets.sort(), [0, 1]);
    // A route with a single category sits at the base altitude.
    assert.equal(arcs.find((a) => a.route === 'ATH-BCN').offsetIndex, 0);
});

test('offsets separate altitudes so sibling arcs do not coincide', () => {
    const arcs = aggregateRoutes(HISTORY, (f) => f.airline)
        .filter((a) => a.route === 'ATH-FCO')
        .map((a) => FlightGlobe.altitudeFor(a.distance_km, a.offsetIndex));
    assert.equal(new Set(arcs).size, arcs.length);
});

test('aggregation preserves geometry and distance', () => {
    const flights = [{ id: 'x', dep_iata: 'ATH', dest_iata: 'FCO', distance_km: 1086,
                       startLat: 37.9, startLng: 23.9, endLat: 41.8, endLng: 12.2 }];
    const [arc] = aggregateRoutes(flights);
    assert.equal(arc.distance_km, 1086);
    assert.deepEqual(
        [arc.startLat, arc.startLng, arc.endLat, arc.endLng],
        [37.9, 23.9, 41.8, 12.2]);
});

test('aggregation of an empty history is empty', () => {
    assert.deepEqual(aggregateRoutes([]), []);
});

test('the real shape of the problem: 25 flights, 11 routes', () => {
    // Counts taken from the author's actual history, which is what made the
    // stacked-arc rendering unreadable.
    const counts = { 'ATH-FCO': 9, 'ATH-BCN': 2, 'ATH-BLQ': 2, 'ATH-VIE': 2,
                     'ATH-MLA': 2, 'ATH-MAD': 2, 'FCO-TGD': 2, 'ATH-OTP': 1,
                     'AGP-OTP': 1, 'AGP-VLC': 1, 'ATH-VLC': 1 };
    const flights = [];
    let id = 0;
    for (const [route, n] of Object.entries(counts)) {
        const [dep, dest] = route.split('-');
        for (let i = 0; i < n; i += 1) {
            flights.push({ id: `f${id += 1}`, dep_iata: dep, dest_iata: dest,
                           distance_km: 1086 });
        }
    }
    assert.equal(flights.length, 25);
    const arcs = aggregateRoutes(flights);
    assert.equal(arcs.length, 11, '11 arcs instead of 25');
    assert.equal(Math.max(...arcs.map((a) => a.count)), 9);
});
