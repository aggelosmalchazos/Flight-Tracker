/** Number, distance and duration formatting, honouring the unit setting. */

let units = 'km';

export function setUnits(value) {
    units = value === 'mi' ? 'mi' : 'km';
}

const KM_PER_MILE = 1.609344;

/** Convert a km value into the display unit. */
export function toDisplayDistance(km) {
    return units === 'mi' ? (km || 0) / KM_PER_MILE : (km || 0);
}

export function distanceUnit() {
    return units;
}

/** "1,904 km" */
export function distance(km, { decimals = 0, withUnit = true } = {}) {
    const value = toDisplayDistance(km);
    const text = value.toLocaleString(undefined, {
        minimumFractionDigits: decimals, maximumFractionDigits: decimals,
    });
    return withUnit ? `${text} ${units}` : text;
}

export function number(value, decimals = 0) {
    return (value || 0).toLocaleString(undefined, {
        minimumFractionDigits: decimals, maximumFractionDigits: decimals,
    });
}

/** 2.989 -> "2h 59m"; 55.93 -> "2d 7h" once past a day. */
export function duration(hours, { long = false } = {}) {
    if (!hours && hours !== 0) return '--';
    const totalMinutes = Math.round(hours * 60);
    const days = Math.floor(totalMinutes / 1440);
    const h = Math.floor((totalMinutes % 1440) / 60);
    const m = totalMinutes % 60;
    if (long && days > 0) return `${days}d ${h}h`;
    if (days > 0) return `${days}d ${h}h`;
    return m ? `${h}h ${m}m` : `${h}h`;
}

/** Hours as a plain total, for "time in the air" style figures. */
export function totalDuration(hours) {
    const days = Math.floor(hours / 24);
    const rest = Math.round(hours % 24);
    return days > 0 ? `${days}d ${rest}h` : `${Math.round(hours)}h`;
}

export function mass(kg) {
    if (kg >= 1000) return `${number(kg / 1000, 2)} t`;
    return `${number(kg)} kg`;
}

/** "2025-06-10" -> "10 Jun 2025" */
export function date(iso) {
    if (!iso) return '';
    const parsed = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(parsed.getTime())) return iso;
    return parsed.toLocaleDateString(undefined, {
        day: 'numeric', month: 'short', year: 'numeric',
    });
}

/** Escape text destined for innerHTML. */
export function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
}

export function plural(count, singular, pluralForm) {
    return count === 1 ? singular : (pluralForm || `${singular}s`);
}
