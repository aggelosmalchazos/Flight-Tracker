/**
 * Every call to the server goes through here.
 *
 * The old page called fetch directly with no error handling: with the server
 * down, submitting the form threw an unhandled rejection and the user saw
 * nothing at all. Here a failed request always produces an ApiError carrying
 * a message worth showing.
 *
 * The version token from the last read is sent back on every write, so a
 * second tab editing the same file gets a 409 instead of silently winning.
 */

export class ApiError extends Error {
    constructor(message, { status = 0, payload = null } = {}) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.payload = payload;
    }
}

let version = null;

function rememberVersion(payload) {
    if (payload && typeof payload.version === 'string') version = payload.version;
    return payload;
}

async function request(path, { method = 'GET', body, signal } = {}) {
    const headers = {};
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (version && method !== 'GET') headers['X-History-Version'] = version;

    let response;
    try {
        response = await fetch(path, {
            method, headers, signal,
            body: body === undefined ? undefined : JSON.stringify(body),
        });
    } catch (error) {
        if (error.name === 'AbortError') throw error;
        throw new ApiError(
            'Could not reach the server. Is it still running?', { status: 0 });
    }

    let payload = null;
    const text = await response.text();
    if (text) {
        try {
            payload = JSON.parse(text);
        } catch {
            // A proxy or crash can return HTML where JSON was expected.
            if (!response.ok) {
                throw new ApiError(
                    `Server error (${response.status}).`, { status: response.status });
            }
        }
    }

    if (!response.ok) {
        throw new ApiError(
            (payload && payload.message) || `Request failed (${response.status}).`,
            { status: response.status, payload });
    }
    return rememberVersion(payload);
}

export const api = {
    bootstrap: () => request('/api/bootstrap'),
    history: () => request('/api/history'),
    addFlight: (data) => request('/api/flights', { method: 'POST', body: data }),
    editFlight: (id, data) =>
        request(`/api/flights/${encodeURIComponent(id)}`, { method: 'PUT', body: data }),
    deleteFlight: (id) =>
        request(`/api/flights/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    restoreFlight: (flight) =>
        request('/api/flights/restore', { method: 'POST', body: { flight } }),
    importFlights: (payload) =>
        request('/api/flights/import', { method: 'POST', body: payload }),
    searchAirports: (query, signal) =>
        request(`/api/airports/search?q=${encodeURIComponent(query)}`, { signal }),
    saveSettings: (data) => request('/api/settings', { method: 'POST', body: data }),
    countries: () => request('/api/countries'),
    exportUrl: (format) => `/api/export?format=${encodeURIComponent(format)}`,
};
