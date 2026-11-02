/**
 * The one place colour is defined.
 *
 * Previously the globe used a hardcoded blue/cyan/white scheme and the charts
 * a separate palette, so an airline was one colour in a doughnut and nothing
 * on the globe. Both now draw from these slots.
 *
 * Every set below was checked with the data-viz palette validator against the
 * dark chart surface (#1a1a19): the six categorical slots pass the adjacent
 * pairlist, and DEP_ARR and SEAT pass all-pairs. ROUTE_HUE is a step of the
 * validated single-hue blue ordinal ramp.
 */

/** Categorical slots, in fixed order. Never cycle past the end -- fold to OTHER. */
export const SERIES = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300'];
export const OTHER = '#898781';

/**
 * Colour on the globe splits by what a thing *is*, not by which palette slot
 * was next:
 *
 *   white   movement -- the route arcs
 *   blue    places   -- airport dots, visited-country shading, the UI accent
 *   amber   the sun  -- the solar terminator, and nothing else
 *
 * Arcs are near-white because they have to read over ocean, land, ice and
 * cloud alike. The chart palette's blue was validated against a flat dark
 * chart surface, which is not what the globe is; on blue ocean it washed out.
 * How often a route was flown is carried by arc *width*, so the default view
 * needs one colour rather than a scale.
 */
export const ROUTE_HUE = '#f4f4f2';

/** A dimmed arc, for routes other than the selected one. */
export const ROUTE_DIM = 'rgba(244, 244, 242, 0.16)';

/**
 * Airport dots. Distinct from the white arcs so nodes and routes stay
 * readable as separate things, and tied to the blue of the visited-country
 * shading, since both answer "where".
 */
export const AIRPORT_DOT = '#86b6ef';

/** Two-slot set for the departures/arrivals stack. */
export const DEP_ARR = ['#3987e5', '#d95926'];

/** Fixed colours for entities that should never change hue between charts. */
export const SEAT = { Window: '#3987e5', Middle: '#d95926', Aisle: '#199e70' };
export const HAUL = { Domestic: '#3987e5', 'Short Haul': '#199e70', 'Long Haul': '#c98500' };
export const CABIN = {
    Economy: '#3987e5', 'Premium Economy': '#199e70',
    Business: '#c98500', First: '#d55181',
};
export const MANUFACTURER = {
    Airbus: '#3987e5', Boeing: '#d95926', Embraer: '#199e70',
    Bombardier: '#c98500', ATR: '#d55181', Unknown: OTHER,
};

export const INK = {
    primary: '#ffffff',
    secondary: '#c3c2b7',
    muted: '#898781',
    grid: '#2c2c2a',
    axis: '#383835',
    surface: '#1a1a19',
};

/** Colour for categorical slot `index`, folding anything past the slots to OTHER. */
export function slot(index) {
    return index < SERIES.length ? SERIES[index] : OTHER;
}

/**
 * Stable colour for a named entity: the same airline keeps its colour as
 * other series come and go, because the index comes from a fixed ordering
 * rather than from the entity's current rank.
 */
export function forNames(names) {
    const map = new Map();
    names.forEach((name, index) => map.set(name, name === 'Other' ? OTHER : slot(index)));
    return map;
}
