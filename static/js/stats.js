/**
 * The statistics tab: a hero figure, stat tiles and record cards.
 *
 * All of these numbers are computed server-side (and unit-tested); this module
 * only formats and places them.
 */
import { distance, distanceUnit, esc, mass, number, plural, totalDuration } from './format.js';

function set(id, value, { sub, textual = false } = {}) {
    const element = document.getElementById(id);
    if (!element) return;
    element.textContent = value;
    element.classList.toggle('is-text', textual);
    if (sub !== undefined) {
        const subElement = document.getElementById(`${id}-sub`);
        if (subElement) subElement.textContent = sub;
    }
}

function tile(label, value, sub, { textual = false } = {}) {
    return `
        <div class="stat-box">
            <div class="stat-value${textual ? ' is-text' : ''}">${esc(value)}</div>
            <div class="stat-label">${esc(label)}</div>
            ${sub ? `<div class="stat-sub">${esc(sub)}</div>` : ''}
        </div>`;
}

function card(label, value, sub, { accent } = {}) {
    return `
        <div class="fact-card"${accent ? ` style="border-left-color:${esc(accent)}"` : ''}>
            <div class="fact-label">${esc(label)}</div>
            <div class="fact-value">${esc(value)}</div>
            ${sub ? `<div class="fact-sub">${esc(sub)}</div>` : ''}
        </div>`;
}

/** The headline tiles on the Controls tab. */
export function renderSummary(stats) {
    const { totals } = stats;
    const host = document.getElementById('summary-tiles');
    if (!host) return;

    if (!totals.flights) {
        host.innerHTML = '';
        return;
    }

    host.innerHTML = [
        tile('Flights', number(totals.flights)),
        tile(`Total ${distanceUnit()}`, distance(totals.distance_km, { withUnit: false })),
        tile('Countries', number(totals.countries)),
        tile('Airports', number(totals.airports)),
        tile('Continents', number(totals.continents),
            totals.continent_names.join(', ')),
        tile('Time in the air', totalDuration(totals.duration_hours),
            totals.duration_measured_count
                ? `${totals.duration_measured_count} measured, rest estimated`
                : 'estimated from distance'),
    ].join('');
}

/** The full dashboard on the Statistics tab. */
export function renderStats(stats) {
    const { totals, records } = stats;
    const empty = document.getElementById('stats-empty');
    const body = document.getElementById('stats-body');
    if (!totals.flights) {
        if (empty) empty.classList.remove('hidden');
        if (body) body.classList.add('hidden');
        return;
    }
    if (empty) empty.classList.add('hidden');
    if (body) body.classList.remove('hidden');

    renderHero(stats);
    renderTotals(stats);
    renderRecords(records, totals);
    renderDataQuality(stats);
}

function renderHero(stats) {
    const { totals } = stats;
    const host = document.getElementById('stats-hero');
    if (!host) return;
    const laps = totals.earth_laps;
    const context = laps >= 1
        ? `${number(laps, 2)} times around the Earth`
        : `${Math.round(laps * 100)}% of the way around the Earth`;
    host.innerHTML = `
        <div class="hero-value">${esc(distance(totals.distance_km, { withUnit: false }))}
            <span class="hero-unit">${esc(distanceUnit())}</span></div>
        <div class="hero-label">Distance flown</div>
        <div class="hero-context">${esc(context)} &middot;
            ${esc(number(totals.moon_fraction * 100, 1))}% of the way to the Moon</div>`;
}

function renderTotals(stats) {
    const { totals } = stats;
    const host = document.getElementById('stats-totals');
    if (!host) return;

    const tiles = [
        tile('Average flight', distance(totals.average_distance_km),
            totalDuration(totals.average_duration_hours)),
        tile('Airlines', number(totals.airlines)),
        tile('Aircraft types', number(totals.aircraft_types),
            `${number(totals.airframes)} ${plural(totals.airframes, 'airframe')} logged`),
        tile('Domestic / international',
            `${number(totals.domestic)} / ${number(totals.international)}`, '',
            { textual: true }),
        tile('Timezones crossed', number(totals.timezone_hours_crossed, 1),
            'hours of offset, added up'),
        tile('Carbon', mass(totals.co2_kg),
            `like driving ${number(totals.co2_car_km)} km`),
    ];

    if (totals.equator_crossings) {
        tiles.push(tile('Equator crossings', number(totals.equator_crossings)));
    }
    if (totals.antimeridian_crossings) {
        tiles.push(tile('Date line crossings', number(totals.antimeridian_crossings)));
    }
    if (totals.red_eyes) {
        tiles.push(tile('Red-eyes', number(totals.red_eyes),
            `${number(totals.overnights)} overnight`));
    }
    if (totals.delay_average_minutes !== null) {
        tiles.push(tile('Average delay', `${number(totals.delay_average_minutes, 1)} min`,
            `${number(totals.on_time_rate, 1)}% within 15 min`));
    }
    if (totals.cancelled || totals.diverted) {
        tiles.push(tile('Disrupted',
            `${number(totals.cancelled)} / ${number(totals.diverted)}`,
            'cancelled / diverted', { textual: true }));
    }
    host.innerHTML = tiles.join('');
}

function renderRecords(records, totals) {
    const host = document.getElementById('stats-records');
    if (!host) return;
    if (!records || !records.longest) {
        host.innerHTML = '';
        return;
    }

    const cards = [];
    const flightSub = (record) => [record.date, record.flight_no, record.airline]
        .filter(Boolean).join(' · ');

    cards.push(card('Longest flight', records.longest.label,
        `${distance(records.longest.value)} · ${flightSub(records.longest)}`));
    cards.push(card('Shortest flight', records.shortest.label,
        `${distance(records.shortest.value)} · ${flightSub(records.shortest)}`,
        { accent: 'var(--series-2)' }));

    if (records.most_flown_route) {
        cards.push(card('Most flown route', records.most_flown_route.name,
            `${number(records.most_flown_route.count)} times`,
            { accent: 'var(--series-3)' }));
    }
    if (records.most_visited_airport) {
        cards.push(card('Most visited airport',
            `${records.most_visited_airport.name} — ${records.most_visited_airport.detail}`,
            `${number(records.most_visited_airport.count)} visits`,
            { accent: 'var(--series-3)' }));
    }
    if (records.furthest_from_home) {
        cards.push(card('Furthest from home',
            `${records.furthest_from_home.iata} — ${records.furthest_from_home.name}`,
            distance(records.furthest_from_home.distance_km),
            { accent: 'var(--series-4)' }));
    }
    if (records.highest_airport) {
        cards.push(card('Highest airport',
            `${records.highest_airport.iata} — ${records.highest_airport.name}`,
            `${number(records.highest_airport.elevation_ft)} ft `
            + `(${number(records.highest_airport.elevation_m)} m)`,
            { accent: 'var(--series-4)' }));
    }
    if (records.lowest_airport) {
        cards.push(card('Lowest airport',
            `${records.lowest_airport.iata} — ${records.lowest_airport.name}`,
            `${number(records.lowest_airport.elevation_ft)} ft `
            + `(${number(records.lowest_airport.elevation_m)} m)`,
            { accent: 'var(--series-4)' }));
    }
    if (records.northernmost) {
        cards.push(card('Northernmost',
            `${records.northernmost.iata} — ${records.northernmost.name}`,
            `${number(records.northernmost.lat, 2)}°N`,
            { accent: 'var(--series-5)' }));
    }
    if (records.southernmost) {
        cards.push(card('Southernmost',
            `${records.southernmost.iata} — ${records.southernmost.name}`,
            `${number(Math.abs(records.southernmost.lat), 2)}°`
            + `${records.southernmost.lat >= 0 ? 'N' : 'S'}`,
            { accent: 'var(--series-5)' }));
    }
    if (records.longest_duration) {
        cards.push(card('Longest time aboard', records.longest_duration.label,
            totalDuration(records.longest_duration.value)));
    }
    if (records.longest_gap) {
        cards.push(card('Longest gap',
            `${number(records.longest_gap.days)} days`,
            `${records.longest_gap.from} to ${records.longest_gap.to}`,
            { accent: 'var(--series-other)' }));
    }
    if (records.longest_streak_months) {
        cards.push(card('Longest streak',
            `${number(records.longest_streak_months.months)} `
            + `${plural(records.longest_streak_months.months, 'month')} in a row`,
            `${records.longest_streak_months.from} to ${records.longest_streak_months.to}`,
            { accent: 'var(--series-other)' }));
    }
    if (records.first_flight) {
        cards.push(card('Logged range',
            `${records.first_flight} → ${records.last_flight}`,
            `${number(totals.flights)} flights`,
            { accent: 'var(--series-other)' }));
    }
    if (records.hemispheres && records.hemispheres.length) {
        const names = { N: 'Northern', S: 'Southern', E: 'Eastern', W: 'Western' };
        cards.push(card('Hemispheres',
            records.hemispheres.map((key) => names[key]).join(', '),
            `${records.hemispheres.length} of 4`,
            { accent: 'var(--series-other)' }));
    }

    host.innerHTML = cards.join('');
}

/**
 * What is missing from the data, stated plainly.
 *
 * Several stats can only exist once the underlying field is filled in, so
 * saying so is more useful than quietly showing an empty chart.
 */
function renderDataQuality(stats) {
    const quality = stats.data_quality;
    const host = document.getElementById('data-quality');
    if (!host || !quality) return;

    const notes = [];
    if (quality.unresolved.length) {
        notes.push(`${quality.unresolved.length} ${plural(quality.unresolved.length,
            'flight')} could not be placed on the globe: `
            + quality.unresolved.map((item) => item.label).join(', '));
    }
    if (quality.missing_times) {
        notes.push(`${quality.missing_times} of ${quality.total} `
            + `${plural(quality.total, 'flight')} have no times, so their duration `
            + 'is estimated from distance and the time-of-day chart is incomplete.');
    }
    if (quality.suspect_durations.length) {
        notes.push(`${quality.suspect_durations.length} `
            + `${plural(quality.suspect_durations.length, 'flight')} have times that `
            + 'give an unlikely duration — check the arrival time or add an '
            + 'arrival date: '
            + quality.suspect_durations.map((item) => item.label).join(', '));
    }
    if (quality.unrecognised_aircraft.length) {
        notes.push('Aircraft not in the catalogue, so they are excluded from the '
            + `family and manufacturer charts: ${quality.unrecognised_aircraft.join(', ')}`);
    }
    if (quality.approximate_seats) {
        notes.push(`${quality.approximate_seats} seat `
            + `${plural(quality.approximate_seats, 'position')} assumed a 3-3 cabin `
            + 'because the aircraft type was unknown.');
    }
    if (quality.missing_registration) {
        notes.push(`${quality.missing_registration} ${plural(quality.missing_registration,
            'flight')} have no registration, so repeat airframes cannot be spotted.`);
    }

    if (!notes.length) {
        host.innerHTML = '';
        host.classList.add('hidden');
        return;
    }
    host.classList.remove('hidden');
    host.innerHTML = `
        <div class="banner banner-warning">
            <div class="banner-title">Gaps in the data</div>
            <ul style="margin:0; padding-left:18px; line-height:1.6;">
                ${notes.map((note) => `<li>${esc(note)}</li>`).join('')}
            </ul>
        </div>`;
}

export { set };
