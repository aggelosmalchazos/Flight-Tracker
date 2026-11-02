/**
 * Wiring: load once, then keep the globe, charts, list and form in step.
 *
 * Every mutating endpoint returns the full history plus freshly computed
 * stats, so there is exactly one place that fans an update out to the views.
 */
import { api } from './api.js';
import { renderCharts } from './charts.js';
import { FlightForm } from './form.js';
import { FlightGlobe } from './globe.js';
import { HistoryList, wireCardKeyboard } from './history.js';
import { SettingsPanel, wireDataControls } from './settings.js';
import { renderStats, renderSummary } from './stats.js';
import { Timeline } from './timeline.js';
import { showError, showToast, confirmDialog } from './toast.js';
import { esc } from './format.js';

const state = {
    flights: [],
    stats: null,
    settings: null,
    reference: null,
    selectedId: null,
    selectedRoute: null,
};

let globe;
let historyList;
let timeline;
let form;
let settingsPanel;

// --- tabs ----------------------------------------------------------------

function switchTab(name) {
    document.querySelectorAll('[role="tab"]').forEach((tab) => {
        const selected = tab.dataset.tab === name;
        tab.setAttribute('aria-selected', String(selected));
        tab.tabIndex = selected ? 0 : -1;
    });
    document.querySelectorAll('[role="tabpanel"]').forEach((panel) => {
        panel.classList.toggle('hidden', panel.dataset.panel !== name);
    });
}

function wireTabs() {
    const tabs = [...document.querySelectorAll('[role="tab"]')];
    tabs.forEach((tab) => {
        tab.addEventListener('click', () => switchTab(tab.dataset.tab));
        // Arrow-key navigation, as the tab pattern expects.
        tab.addEventListener('keydown', (event) => {
            const index = tabs.indexOf(tab);
            let next = null;
            if (event.key === 'ArrowRight') next = tabs[(index + 1) % tabs.length];
            if (event.key === 'ArrowLeft') next = tabs[(index - 1 + tabs.length) % tabs.length];
            if (event.key === 'Home') [next] = tabs;
            if (event.key === 'End') next = tabs[tabs.length - 1];
            if (!next) return;
            event.preventDefault();
            switchTab(next.dataset.tab);
            next.focus();
        });
    });
}

// --- the single update path ----------------------------------------------

function applyPayload(payload) {
    if (!payload) return;
    if (payload.settings) {
        state.settings = payload.settings;
        settingsPanel.load(payload.settings);
        globe.setTexture(payload.settings.globe_texture);
        globe.colorMode = payload.settings.arc_color_mode;
        globe.setTerminatorVisible(payload.settings.show_day_night);
        globe.setArcAnimation(payload.settings.arc_animation);
    }
    if (payload.flights) state.flights = payload.flights;
    if (payload.stats) state.stats = payload.stats;

    globe.setFlights(state.flights);
    timeline.setFlights(state.flights);
    historyList.setFlights(state.flights);
    form.updateSuggestions(state.flights);
    renderSummary(state.stats);
    renderStats(state.stats);
    renderCharts(state.stats);

    document.getElementById('globe-hint')
        .classList.toggle('hidden', state.flights.length > 0);
    updateHomeHint();
}

function updateHomeHint() {
    const hint = document.getElementById('home-hint');
    if (!hint) return;
    const hasHome = Boolean(state.settings && state.settings.home_iata);
    hint.classList.toggle('hidden', hasHome || !state.flights.length);
}

// --- selection -----------------------------------------------------------

function selectFlight(id, { focus = true } = {}) {
    const flight = state.flights.find((item) => item.id === id);
    if (!flight) return;
    state.selectedId = id;
    globe.select(id);
    historyList.select(id);
    if (focus) globe.focusFlight(flight);
}

/**
 * Clicking an arc opens the route behind it.
 *
 * One arc now stands for every crossing of a route, so a click filters the
 * history to that route instead of selecting a single flight -- which is the
 * point: it is how you get from a thick ATH-FCO line to its nine flights.
 */
function selectRoute(arc) {
    if (!arc) return;
    state.selectedRoute = arc.route;
    historyList.setRouteFilter(arc.route);
    globe.select(arc.ids[0]);
    globe.focusRoute(arc);
    switchTab('controls');
}

function clearRoute() {
    state.selectedRoute = null;
    state.selectedId = null;
    globe.clearSelection();
}

async function deleteFlight(id) {
    const flight = state.flights.find((item) => item.id === id);
    if (!flight) return;
    const confirmed = await confirmDialog({
        title: 'Delete this flight?',
        body: `<p><b>${esc(flight.flight_no || flight.label)}</b> &mdash;
               ${esc(flight.label)}${flight.date ? ` on ${esc(flight.date)}` : ''}</p>`,
        confirmLabel: 'Delete',
        tone: 'danger',
    });
    if (!confirmed) return;
    try {
        const payload = await api.deleteFlight(id);
        applyPayload(payload);
        const removed = payload.removed;
        showToast('Flight deleted', {
            actionLabel: 'Undo',
            timeout: 9000,
            onAction: async () => {
                try {
                    applyPayload(await api.restoreFlight(removed));
                    showToast('Restored');
                } catch (error) {
                    showError(error);
                }
            },
        });
    } catch (error) {
        showError(error);
    }
}

function editFlight(id) {
    const flight = state.flights.find((item) => item.id === id);
    if (!flight) return;
    switchTab('controls');
    form.startEdit(flight);
    const panel = document.getElementById('panel-controls');
    if (typeof panel.scrollTo === 'function') {
        panel.scrollTo({ top: 0, behavior: 'smooth' });
    } else {
        panel.scrollTop = 0;
    }
    document.getElementById('flight_no').focus();
}

// --- globe chrome --------------------------------------------------------

function wireGlobeToolbar() {
    document.getElementById('view-all-btn')
        .addEventListener('click', () => globe.fitToData());

    document.getElementById('save-image-btn').addEventListener('click', async () => {
        try {
            const blob = await globe.toPngBlob();
            if (!blob) throw new Error('The browser would not produce an image.');
            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = url;
            link.download = `flight-globe-${new Date().toISOString().slice(0, 10)}.png`;
            link.click();
            URL.revokeObjectURL(url);
            showToast('Image saved', { type: 'success' });
        } catch (error) {
            showError(error);
        }
    });
}

// --- keyboard shortcuts --------------------------------------------------

function wireShortcuts() {
    document.addEventListener('keydown', (event) => {
        const inField = /^(INPUT|SELECT|TEXTAREA)$/.test(event.target.tagName);
        if (event.key === 'Escape') {
            if (form.editingId) form.cancelEdit();
            else if (state.selectedRoute) {
                historyList.setRouteFilter(null);
                clearRoute();
            }
            return;
        }
        if (inField || event.metaKey || event.ctrlKey || event.altKey) return;

        switch (event.key) {
            case '1': switchTab('controls'); break;
            case '2': switchTab('stats'); break;
            case '3': switchTab('settings'); break;
            case 'n':
                switchTab('controls');
                document.getElementById('flight_no').focus();
                break;
            case '/':
                event.preventDefault();
                switchTab('controls');
                document.getElementById('history-filter').focus();
                break;
            case 'v': globe.fitToData(); break;
            case 'p': document.getElementById('timeline-play').click(); break;
            case '?': switchTab('settings'); break;
            default: break;
        }
    });
}

// --- start ---------------------------------------------------------------

async function start() {
    const mount = document.getElementById('globe-mount');
    globe = new FlightGlobe(mount, {
        onArcClick: (arc) => selectRoute(arc),
        onAirportClick: (iata) => globe.focusAirport(iata),
    });
    globe.setLegendTarget(document.getElementById('arc-legend'));

    const hideLoader = () => {
        const loader = document.getElementById('loader');
        loader.style.opacity = '0';
        setTimeout(() => loader.classList.add('hidden'), 500);
    };
    globe.onReady(hideLoader);
    // The textures are local now, but never leave the loader up forever.
    setTimeout(hideLoader, 8000);

    wireTabs();
    wireGlobeToolbar();
    wireShortcuts();

    historyList = new HistoryList({
        container: document.getElementById('history-list'),
        filterInput: document.getElementById('history-filter'),
        sortSelect: document.getElementById('history-sort'),
        onSelect: (id) => selectFlight(id),
        onEdit: editFlight,
        onDelete: deleteFlight,
    });
    historyList.onClearRoute = clearRoute;
    wireCardKeyboard(document.getElementById('history-list'), (id) => selectFlight(id));

    timeline = new Timeline({
        root: document.getElementById('timeline'),
        onChange: (visible) => globe.setVisible(visible),
    });

    settingsPanel = new SettingsPanel({ onApply: applyPayload });

    let bootstrap;
    try {
        bootstrap = await api.bootstrap();
    } catch (error) {
        hideLoader();
        showError(error);
        document.getElementById('globe-hint').classList.remove('hidden');
        return;
    }

    state.reference = bootstrap.reference;
    form = new FlightForm({
        form: document.getElementById('flight-form'),
        reference: bootstrap.reference,
        onSaved: applyPayload,
    });

    wireDataControls({
        onImported: applyPayload,
        onRefresh: async () => {
            try {
                applyPayload(await api.history());
                showToast('Reloaded from disk');
            } catch (error) {
                showError(error);
            }
        },
    });

    applyPayload(bootstrap);

    // The choropleth is optional: with no cached borders and no network the
    // rest of the app still works.
    try {
        const geojson = await api.countries();
        globe.setCountries(geojson);
    } catch {
        // Nothing to do -- the globe simply has no country shading.
    }

    globe.updateTerminator();
    // The terminator moves about 15 degrees an hour; once a minute is plenty.
    setInterval(() => globe.updateTerminator(), 60000);

    if (state.flights.length) globe.fitToData();
}

start();
