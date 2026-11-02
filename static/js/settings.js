/**
 * The settings tab -- the customisability the project had been missing.
 *
 * A home airport unlocks every distance-from-home statistic; the unit choice
 * applies everywhere at once; the globe texture and arc colouring are stored
 * server-side so they survive a reload.
 */
import { api } from './api.js';
import { setUnits } from './format.js';
import { showError, showToast } from './toast.js';

const CONTROLS = {
    home_iata: 'setting-home',
    units: 'setting-units',
    globe_texture: 'setting-texture',
    arc_color_mode: 'setting-arc-mode',
    routing_factor: 'setting-routing',
    show_day_night: 'setting-day-night',
    arc_animation: 'setting-arc-animation',
};

export class SettingsPanel {
    constructor({ onApply }) {
        this.onApply = onApply;
        this.settings = {};
        this.saveTimer = null;

        Object.entries(CONTROLS).forEach(([key, id]) => {
            const control = document.getElementById(id);
            if (!control) return;
            const event = control.tagName === 'SELECT' || control.type === 'checkbox'
                ? 'change' : 'input';
            control.addEventListener(event, () => this.onControlChange(key, control));
        });

        // Mirrored controls on the globe toolbar.
        const texture = document.getElementById('globe-texture');
        if (texture) {
            texture.addEventListener('change', () =>
                this.update({ globe_texture: texture.value }));
        }
        const arcMode = document.getElementById('globe-arc-mode');
        if (arcMode) {
            arcMode.addEventListener('change', () =>
                this.update({ arc_color_mode: arcMode.value }));
        }
        const dayNight = document.getElementById('globe-day-night');
        if (dayNight) {
            dayNight.addEventListener('click', () => {
                this.update({ show_day_night: !this.settings.show_day_night });
            });
        }
    }

    onControlChange(key, control) {
        const value = control.type === 'checkbox' ? control.checked : control.value;
        // The home airport is typed, so debounce it; the rest are discrete.
        if (key === 'home_iata' || key === 'routing_factor') {
            clearTimeout(this.saveTimer);
            this.saveTimer = setTimeout(() => this.update({ [key]: value }), 600);
        } else {
            this.update({ [key]: value });
        }
    }

    async update(patch) {
        // Apply locally first so the UI feels immediate, then persist.
        this.settings = { ...this.settings, ...patch };
        this.reflect(this.settings);
        setUnits(this.settings.units);
        try {
            const payload = await api.saveSettings(patch);
            this.settings = payload.settings;
            this.reflect(this.settings);
            setUnits(this.settings.units);
            this.onApply(payload);
        } catch (error) {
            showError(error);
        }
    }

    /** Push the current values into every control, including the mirrors. */
    reflect(settings) {
        this.settings = settings;
        Object.entries(CONTROLS).forEach(([key, id]) => {
            const control = document.getElementById(id);
            if (!control || document.activeElement === control) return;
            if (control.type === 'checkbox') control.checked = Boolean(settings[key]);
            else control.value = settings[key] ?? '';
        });
        const texture = document.getElementById('globe-texture');
        if (texture) texture.value = settings.globe_texture;
        const arcMode = document.getElementById('globe-arc-mode');
        if (arcMode) arcMode.value = settings.arc_color_mode;
        const dayNight = document.getElementById('globe-day-night');
        if (dayNight) {
            dayNight.setAttribute('aria-pressed', String(Boolean(settings.show_day_night)));
        }
        const routingNote = document.getElementById('routing-note');
        if (routingNote) {
            const factor = Number(settings.routing_factor || 1);
            routingNote.textContent = factor > 1
                ? `Distances are padded by ${Math.round((factor - 1) * 100)}% to allow `
                  + 'for airways and routing.'
                : 'Distances are the pure great-circle figure.';
        }
    }

    load(settings) {
        setUnits(settings.units);
        this.reflect(settings);
    }
}

/** Import, export and the destructive actions. */
export function wireDataControls({ onImported, onRefresh }) {
    const fileInput = document.getElementById('import-file');
    document.getElementById('import-btn')
        .addEventListener('click', () => fileInput.click());

    fileInput.addEventListener('change', async (event) => {
        const file = event.target.files[0];
        event.target.value = '';          // allow re-importing the same file
        if (!file) return;
        let text;
        try {
            text = await file.text();
        } catch (error) {
            showError(error);
            return;
        }
        let payload;
        if (file.name.toLowerCase().endsWith('.csv')) {
            payload = { csv: text };
        } else {
            try {
                payload = JSON.parse(text);
            } catch (error) {
                showError(new Error(`${file.name} is not valid JSON: ${error.message}`));
                return;
            }
        }
        try {
            const result = await api.importFlights(payload);
            onImported(result);
            showImportReport(result.report);
        } catch (error) {
            showError(error);
        }
    });

    document.querySelectorAll('[data-export]').forEach((button) => {
        button.addEventListener('click', () => {
            window.location.href = api.exportUrl(button.dataset.export);
        });
    });

    const refresh = document.getElementById('refresh-btn');
    if (refresh) refresh.addEventListener('click', onRefresh);
}

/** Per-row outcome, instead of the old bare "skipped 7". */
function showImportReport(report) {
    if (!report) return;
    const dialog = document.getElementById('import-dialog');
    const interesting = report.rows.filter((row) => row.status !== 'added');
    const summary = `${report.added} added, ${report.skipped} skipped, `
        + `${report.failed} failed, out of ${report.total}.`;

    dialog.innerHTML = `
        <h2>Import finished</h2>
        <p>${summary}</p>
        ${interesting.length ? `
            <div class="import-report">
                <table>
                    <thead><tr><th scope="col">Row</th><th scope="col">Flight</th>
                        <th scope="col">Outcome</th><th scope="col">Reason</th></tr></thead>
                    <tbody>${interesting.map((row) => `
                        <tr>
                            <td>${row.row}</td>
                            <td>${escapeHtml(row.label)}</td>
                            <td class="status-${row.status}">${row.status}</td>
                            <td>${escapeHtml(row.reason)}</td>
                        </tr>`).join('')}</tbody>
                </table>
            </div>` : '<p>Every row imported cleanly.</p>'}
        <div class="dialog-actions">
            <button type="button" class="btn-primary" data-action="close">Close</button>
        </div>`;
    dialog.querySelector('[data-action="close"]')
        .addEventListener('click', () => dialog.close());
    dialog.showModal();

    showToast(summary, {
        type: report.failed ? 'warning' : 'success',
    });
}

function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
}
