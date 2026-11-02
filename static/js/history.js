/**
 * The flight list: filter, sort and paging.
 *
 * Cards are real <button> elements now, so they are reachable and activatable
 * from the keyboard; previously they were divs with an onclick handler, which
 * nothing but a mouse could use. Rendering is also paged -- the old version
 * rebuilt every card on every keystroke.
 */
import { distance, duration, esc, number } from './format.js';

const PAGE_SIZE = 40;

export class HistoryList {
    constructor({ container, filterInput, sortSelect, onSelect, onEdit, onDelete }) {
        this.container = container;
        this.filterInput = filterInput;
        this.sortSelect = sortSelect;
        this.onSelect = onSelect;
        this.onEdit = onEdit;
        this.onDelete = onDelete;
        this.flights = [];
        this.shown = PAGE_SIZE;
        this.selectedId = null;
        this.routeFilter = null;
        this.onClearRoute = null;

        filterInput.addEventListener('input', () => {
            this.shown = PAGE_SIZE;
            this.render();
        });
        sortSelect.addEventListener('change', () => this.render());

        // One listener for the whole list rather than inline handlers per card.
        container.addEventListener('click', (event) => {
            const clear = event.target.closest('[data-action="clear-route"]');
            if (clear) {
                this.setRouteFilter(null);
                if (this.onClearRoute) this.onClearRoute();
                return;
            }
            const action = event.target.closest('[data-action]');
            const card = event.target.closest('[data-flight-id]');
            if (!card) return;
            const id = card.dataset.flightId;
            if (action && action.dataset.action === 'edit') {
                event.stopPropagation();
                this.onEdit(id);
            } else if (action && action.dataset.action === 'delete') {
                event.stopPropagation();
                this.onDelete(id);
            } else if (action && action.dataset.action === 'more') {
                this.shown += PAGE_SIZE;
                this.render();
            } else {
                this.onSelect(id);
            }
        });
    }

    setFlights(flights) {
        this.flights = flights;
        // A route that no longer has any flights should not stay filtered.
        if (this.routeFilter && !flights.some((f) => routeOf(f) === this.routeFilter)) {
            this.routeFilter = null;
        }
        this.render();
    }

    /**
     * Narrow the list to one route, as set by clicking its arc on the globe.
     *
     * One arc now stands for every crossing of a route, so this is how you
     * get from "that thick line" to the nine flights behind it.
     */
    setRouteFilter(route) {
        this.routeFilter = route || null;
        this.shown = PAGE_SIZE;
        this.render();
    }

    select(id) {
        this.selectedId = id;
        this.container.querySelectorAll('[data-flight-id]').forEach((card) => {
            card.setAttribute('aria-current', String(card.dataset.flightId === id));
        });
    }

    visible() {
        const query = this.filterInput.value.toLowerCase().trim();
        let list = this.flights.slice();
        if (this.routeFilter) {
            list = list.filter((flight) => routeOf(flight) === this.routeFilter);
        }
        if (query) {
            const terms = query.split(/\s+/);
            list = list.filter((flight) => {
                const haystack = [
                    flight.flight_no, flight.label, flight.airline, flight.aircraft_type,
                    flight.date, flight.dep_city, flight.dest_city,
                    flight.dep_country, flight.dest_country, flight.cabin,
                    flight.registration, flight.notes, flight.purpose,
                ].join(' ').toLowerCase();
                return terms.every((term) => haystack.includes(term));
            });
        }

        const sort = this.sortSelect.value;
        const byDate = (a, b) => (a.date || '').localeCompare(b.date || '');
        if (sort === 'recent') list.reverse();
        else if (sort === 'date-desc') list.sort((a, b) => byDate(b, a));
        else if (sort === 'date-asc') list.sort(byDate);
        else if (sort === 'dist-desc') list.sort((a, b) => b.distance_km - a.distance_km);
        else if (sort === 'dist-asc') list.sort((a, b) => a.distance_km - b.distance_km);
        else if (sort === 'duration-desc') {
            list.sort((a, b) => (b.duration_hours || 0) - (a.duration_hours || 0));
        }
        return list;
    }

    routeChip(count) {
        if (!this.routeFilter) return '';
        const label = this.routeFilter.split('-').join(' \u2194 ');
        return `
            <div class="route-chip">
                <span><b>${esc(label)}</b> &middot; ${number(count)}
                    ${count === 1 ? 'flight' : 'flights'}</span>
                <button type="button" data-action="clear-route"
                        aria-label="Show all routes again">&times; Clear</button>
            </div>`;
    }

    render() {
        const list = this.visible();
        const chip = this.routeChip(list.length);
        if (!list.length) {
            this.container.innerHTML = chip + (this.flights.length
                ? '<p class="empty-state">No flights match that filter.</p>'
                : '<p class="empty-state">No flights yet.<br>'
                  + 'Add one above and it will appear on the globe.</p>');
            return;
        }

        const page = list.slice(0, this.shown);
        const cards = page.map((flight) => this.card(flight)).join('');
        const more = list.length > this.shown
            ? `<button type="button" class="btn-ghost load-more" data-action="more"
                       data-flight-id="">Show ${Math.min(PAGE_SIZE,
                           list.length - this.shown)} more
                 (${number(list.length - this.shown)} remaining)</button>`
            : '';
        this.container.innerHTML = chip + cards + more;
        if (this.selectedId) this.select(this.selectedId);
    }

    card(flight) {
        const badges = [];
        if (flight.status === 'cancelled') {
            badges.push('<span class="badge badge-critical">Cancelled</span>');
        }
        if (flight.status === 'diverted') {
            badges.push('<span class="badge badge-warning">Diverted</span>');
        }
        if (flight.red_eye) badges.push('<span class="badge">Red-eye</span>');
        if (flight.duration_suspect) {
            badges.push('<span class="badge badge-warning">Check times</span>');
        }
        if (!flight.resolved) {
            badges.push('<span class="badge badge-warning">Unknown airport</span>');
        }

        const meta = [flight.airline, flight.aircraft_type].filter(Boolean).join(' · ');
        const detail = [
            flight.resolved ? distance(flight.distance_km) : null,
            flight.duration_hours
                ? `${duration(flight.duration_hours)}${flight.duration_measured ? '' : ' est.'}`
                : null,
            flight.cabin,
            flight.seat ? `Seat ${flight.seat}${flight.seat_position
                ? ` (${flight.seat_position.toLowerCase()})` : ''}` : null,
            flight.registration,
        ].filter(Boolean).join(' · ');

        const label = `${flight.flight_no || flight.label} on ${flight.date || 'an unknown date'}`;
        return `
            <div class="flight-card${flight.status === 'cancelled' ? ' is-cancelled' : ''}"
                 data-flight-id="${esc(flight.id)}" role="button" tabindex="0"
                 aria-label="${esc(label)}">
                <div class="card-actions">
                    <button type="button" class="edit" data-action="edit"
                            aria-label="Edit ${esc(label)}" title="Edit">&#9998;</button>
                    <button type="button" class="del" data-action="delete"
                            aria-label="Delete ${esc(label)}" title="Delete">&#10005;</button>
                </div>
                <div class="card-head">
                    <span class="card-no">${esc(flight.flight_no || '—')}</span>
                    <span class="card-date">${esc(flight.date)}</span>
                </div>
                <div class="card-route">${esc(flight.label)}${badges.join('')}</div>
                ${meta ? `<div class="card-meta">${esc(meta)}</div>` : ''}
                ${detail ? `<div class="card-detail">${esc(detail)}</div>` : ''}
            </div>`;
    }
}

/** The unordered airport pair that identifies a route. */
export function routeOf(flight) {
    return [flight.dep_iata, flight.dest_iata].sort().join('-');
}

/** Enter and Space activate a card, matching native button behaviour. */
export function wireCardKeyboard(container, onSelect) {
    container.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        const card = event.target.closest('[data-flight-id]');
        if (!card || !card.dataset.flightId) return;
        event.preventDefault();
        onSelect(card.dataset.flightId);
    });
}
