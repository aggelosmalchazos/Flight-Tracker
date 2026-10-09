/**
 * Node-level tests for the frontend's pure logic.
 *
 * These are the parts that are easy to get wrong and invisible when wrong:
 * the antimeridian-safe camera framing, the solar position, and the
 * formatters. Run with:  node --test tests/js/
 */
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { boundingView, subsolarPoint, terminatorPath } from '../../static/js/globe.js';
import { SERIES, slot, forNames, OTHER, FREQUENCY_RAMP } from '../../static/js/palette.js';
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

test('the frequency ramp is a single brightening hue', () => {
    assert.equal(FREQUENCY_RAMP.length, 3);
    const brightness = FREQUENCY_RAMP.map((hex) => parseInt(hex.slice(1, 3), 16)
        + parseInt(hex.slice(3, 5), 16) + parseInt(hex.slice(5, 7), 16));
    assert.deepEqual(brightness, [...brightness].sort((a, b) => a - b));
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
