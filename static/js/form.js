/**
 * The add/edit form: autocomplete, a live route preview, and submission.
 *
 * The preview is the main addition -- it resolves both airports as you type
 * and shows the distance, the estimated block time and the carbon before you
 * save, so a typo in an IATA code is obvious immediately.
 */
import { api, ApiError } from './api.js';
import { distance, duration, esc, mass, number } from './format.js';
import { showError, showToast, confirmDialog } from './toast.js';

const FIELDS = ['flight_no', 'date', 'dep', 'dest', 'dep_time', 'arr_time',
                'arr_date', 'airline', 'aircraft', 'registration', 'seat',
                'cabin', 'booking_class', 'status', 'delay_minutes', 'purpose',
                'notes'];

export class FlightForm {
    constructor({ form, reference, onSaved }) {
        this.form = form;
        this.reference = reference;
        this.onSaved = onSaved;
        this.editingId = null;
        this.airportCache = new Map();
        this.searchController = null;
        this.searchTimer = null;

        this.form.addEventListener('submit', (event) => this.submit(event));

        ['dep', 'dest'].forEach((id) => {
            const input = this.field(id);
            input.addEventListener('input', () => this.onAirportInput(input));
            input.addEventListener('change', () => this.updatePreview());
            input.addEventListener('blur', () => this.updatePreview());
        });
        ['aircraft', 'cabin', 'date', 'dep_time', 'arr_time', 'arr_date']
            .forEach((id) => {
                const input = this.field(id);
                if (input) input.addEventListener('change', () => this.updatePreview());
            });
        ['change', 'blur'].forEach((event) => this.field('aircraft')
            .addEventListener(event, () => this.showAircraftNote()));

        document.getElementById('swap-airports')
            .addEventListener('click', () => this.swap());
        document.getElementById('cancel-edit')
            .addEventListener('click', () => this.cancelEdit());

        this.populateAircraftList();
        this.setDefaultDate();
    }

    field(id) {
        return document.getElementById(id);
    }

    populateAircraftList() {
        const list = document.getElementById('aircraft-suggestions');
        if (!list) return;
        list.innerHTML = (this.reference.aircraft || [])
            .map((name) => `<option value="${esc(name)}"></option>`).join('');
    }

    /** Airline and aircraft suggestions drawn from what you have flown. */
    updateSuggestions(flights) {
        const airlines = [...new Set(flights.map((f) => f.airline).filter(Boolean))].sort();
        const list = document.getElementById('airline-options');
        if (list) {
            list.innerHTML = airlines
                .map((name) => `<option value="${esc(name)}"></option>`).join('');
        }
        const registrations = [...new Set(flights.map((f) => f.registration)
            .filter(Boolean))].sort();
        const regList = document.getElementById('registration-options');
        if (regList) {
            regList.innerHTML = registrations
                .map((name) => `<option value="${esc(name)}"></option>`).join('');
        }
    }

    setDefaultDate() {
        const input = this.field('date');
        if (input && !input.value) {
            input.value = new Date().toISOString().slice(0, 10);
        }
    }

    // --- autocomplete ----------------------------------------------------

    onAirportInput(input) {
        const query = input.value.trim();
        clearTimeout(this.searchTimer);
        if (query.length < 2) return;
        this.searchTimer = setTimeout(async () => {
            // Abort the previous request so results cannot arrive out of order.
            if (this.searchController) this.searchController.abort();
            this.searchController = new AbortController();
            try {
                const results = await api.searchAirports(query, this.searchController.signal);
                const list = document.getElementById('airport-suggestions');
                list.innerHTML = results.map((airport) => `
                    <option value="${esc(airport.iata)}">
                        ${esc(airport.city)}, ${esc(airport.country)} — ${esc(airport.name)}
                    </option>`).join('');
                results.forEach((airport) => this.airportCache.set(airport.iata, airport));
            } catch (error) {
                if (error.name !== 'AbortError') {
                    // Autocomplete is a convenience: keep the old options.
                }
            }
        }, 180);
    }

    async lookupAirport(code) {
        const iata = (code || '').trim().toUpperCase();
        if (iata.length < 3) return null;
        if (this.airportCache.has(iata)) return this.airportCache.get(iata);
        try {
            const response = await fetch(`/api/airports/${encodeURIComponent(iata)}`);
            if (!response.ok) return null;
            const airport = await response.json();
            this.airportCache.set(iata, airport);
            return airport;
        } catch {
            return null;
        }
    }

    // --- live preview ----------------------------------------------------

    async updatePreview() {
        const note = document.getElementById('route-preview');
        if (!note) return;
        const [dep, dest] = await Promise.all([
            this.lookupAirport(this.field('dep').value),
            this.lookupAirport(this.field('dest').value),
        ]);
        if (!dep || !dest) {
            note.textContent = '';
            return;
        }
        if (dep.iata === dest.iata) {
            note.textContent = 'Departure and destination are the same airport.';
            return;
        }
        const km = greatCircleKm(dep, dest);
        const domestic = dep.country_iso && dep.country_iso === dest.country_iso;
        const bits = [
            `${dep.city || dep.iata} → ${dest.city || dest.iata}`,
            distance(km),
            `about ${duration(blockHours(km))}`,
            `${mass(co2Kg(km, this.field('cabin').value, domestic))} CO₂e`,
        ];
        const shift = (dest.utc_offset ?? 0) - (dep.utc_offset ?? 0);
        if (shift) bits.push(`${shift > 0 ? '+' : ''}${number(shift, 1)} h timezone shift`);
        note.textContent = bits.join(' · ');
    }

    showAircraftNote() {
        const note = document.getElementById('aircraft-note');
        const value = this.field('aircraft').value.trim();
        if (!note) return;
        if (!value) {
            note.textContent = '';
            return;
        }
        fetch(`/api/aircraft/resolve?q=${encodeURIComponent(value)}`)
            .then((response) => response.json())
            .then((entry) => {
                if (entry && entry.canonical) {
                    note.textContent = entry.canonical === value
                        ? `${entry.family} · ${entry.body}`
                        : `Recorded as ${entry.canonical} (${entry.family})`;
                } else {
                    note.textContent = 'Not in the aircraft catalogue — it will be '
                        + 'kept as typed but left out of the family charts.';
                }
            })
            .catch(() => { note.textContent = ''; });
    }

    // --- data ------------------------------------------------------------

    data() {
        const payload = {};
        FIELDS.forEach((id) => {
            const input = this.field(id);
            if (input) payload[id] = input.value;
        });
        return payload;
    }

    reset() {
        this.form.reset();
        this.setDefaultDate();
        const preview = document.getElementById('route-preview');
        if (preview) preview.textContent = '';
        const note = document.getElementById('aircraft-note');
        if (note) note.textContent = '';
    }

    startEdit(flight) {
        this.editingId = flight.id;
        const values = {
            ...flight, dep: flight.dep_iata, dest: flight.dest_iata,
            delay_minutes: flight.delay_minutes ?? '',
        };
        FIELDS.forEach((id) => {
            const input = this.field(id);
            if (input) input.value = values[id] ?? '';
        });
        document.getElementById('edit-banner').classList.remove('hidden');
        document.getElementById('edit-banner-label').textContent =
            flight.label || flight.flight_no || 'this flight';
        document.getElementById('submit-btn').textContent = 'Save changes';
        this.updatePreview();
        this.showAircraftNote();
    }

    cancelEdit() {
        this.editingId = null;
        document.getElementById('edit-banner').classList.add('hidden');
        document.getElementById('submit-btn').textContent = 'Add to globe';
        this.reset();
    }

    swap() {
        const dep = this.field('dep');
        const dest = this.field('dest');
        [dep.value, dest.value] = [dest.value, dep.value];
        const depTime = this.field('dep_time');
        const arrTime = this.field('arr_time');
        [depTime.value, arrTime.value] = [arrTime.value, depTime.value];
        this.updatePreview();
    }

    // --- submit ----------------------------------------------------------

    async submit(event) {
        event.preventDefault();
        const button = document.getElementById('submit-btn');
        button.disabled = true;
        try {
            const payload = this.data();
            const result = this.editingId
                ? await api.editFlight(this.editingId, payload)
                : await this.add(payload);
            if (!result) return;

            if (this.editingId && result.previous) {
                const previous = result.previous;
                showToast('Flight updated', {
                    actionLabel: 'Undo',
                    timeout: 8000,
                    onAction: async () => {
                        try {
                            this.onSaved(await api.restoreFlight(previous));
                            showToast('Reverted');
                        } catch (error) {
                            showError(error);
                        }
                    },
                });
            } else if (!this.editingId) {
                showToast('Flight added', { type: 'success' });
            }
            this.onSaved(result);
            this.cancelEdit();
        } catch (error) {
            showError(error);
        } finally {
            button.disabled = false;
        }
    }

    /** Add, asking first if it looks like a flight already recorded. */
    async add(payload) {
        try {
            return await api.addFlight(payload);
        } catch (error) {
            if (!(error instanceof ApiError) || error.status !== 409
                || !error.payload || !error.payload.needs_confirmation) {
                throw error;
            }
            const existing = error.payload.duplicate_of || [];
            const confirmed = await confirmDialog({
                title: 'Looks like a duplicate',
                body: `<p>You already have ${existing.length === 1 ? 'a flight' : 'flights'}
                        with the same date, route and number:</p>
                       <ul style="line-height:1.7;">${existing.map((flight) => `
                         <li><b>${esc(flight.flight_no || flight.label)}</b>
                             ${esc(flight.label)} on ${esc(flight.date)}</li>`).join('')}</ul>
                       <p>Add this one anyway?</p>`,
                confirmLabel: 'Add anyway',
            });
            if (!confirmed) return null;
            return api.addFlight({ ...payload, allow_duplicate: true });
        }
    }
}

// --- local copies of the server's formulas, for the preview only ---------

const EARTH_RADIUS_KM = 6371.009;

function greatCircleKm(a, b) {
    const rad = Math.PI / 180;
    const lat1 = a.lat * rad;
    const lat2 = b.lat * rad;
    const dLat = lat2 - lat1;
    const dLng = (b.lng - a.lng) * rad;
    const h = Math.sin(dLat / 2) ** 2
        + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) ** 2;
    return 2 * EARTH_RADIUS_KM * Math.asin(Math.sqrt(h));
}

const SPEED_ANCHORS = [[0, 450], [500, 500], [1000, 640], [2000, 750],
                       [4000, 790], [8000, 820], [16000, 835]];

function blockHours(km) {
    if (!km) return 0;
    let speed = SPEED_ANCHORS[SPEED_ANCHORS.length - 1][1];
    for (let i = 0; i < SPEED_ANCHORS.length - 1; i += 1) {
        const [lowKm, lowSpeed] = SPEED_ANCHORS[i];
        const [highKm, highSpeed] = SPEED_ANCHORS[i + 1];
        if (km <= highKm) {
            speed = lowSpeed + ((km - lowKm) / (highKm - lowKm)) * (highSpeed - lowSpeed);
            break;
        }
    }
    return 0.45 + km / speed;
}

const SHORT_HAUL = { economy: 0.1510, 'premium economy': 0.1510,
                     business: 0.2265, first: 0.2265 };
const LONG_HAUL = { economy: 0.1479, 'premium economy': 0.2366,
                    business: 0.4288, first: 0.5915 };

function co2Kg(km, cabin, domestic) {
    if (!km) return 0;
    const key = (cabin || '').trim().toLowerCase();
    if (domestic) return km * 0.2726;
    const table = km >= 3700 ? LONG_HAUL : SHORT_HAUL;
    return km * (table[key] ?? table.economy);
}
