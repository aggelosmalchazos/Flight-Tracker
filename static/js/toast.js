/**
 * Transient messages.
 *
 * The container is an aria-live region, so a screen reader hears "Flight
 * added" or an error; previously these were visual only.
 */
import { esc } from './format.js';

const TYPE_LABEL = {
    error: 'Error', warning: 'Warning', success: 'Success', info: '',
};

export function showToast(message, options = {}) {
    const {
        actionLabel, onAction, timeout = 4500, type = 'info', dismissible = true,
    } = options;
    const container = document.getElementById('toast-container');
    if (!container) return () => {};

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.setAttribute('role', type === 'error' ? 'alert' : 'status');

    const text = document.createElement('span');
    const prefix = TYPE_LABEL[type] ? `${TYPE_LABEL[type]}: ` : '';
    text.textContent = prefix + message;
    toast.appendChild(text);

    let timer;
    const dismiss = () => {
        clearTimeout(timer);
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 220);
    };

    if (actionLabel) {
        const action = document.createElement('button');
        action.className = 'toast-action';
        action.type = 'button';
        action.textContent = actionLabel;
        action.addEventListener('click', () => {
            dismiss();
            if (onAction) onAction();
        });
        toast.appendChild(action);
    }

    if (dismissible) {
        const close = document.createElement('button');
        close.className = 'toast-close';
        close.type = 'button';
        close.setAttribute('aria-label', 'Dismiss');
        close.textContent = '✕';
        close.addEventListener('click', dismiss);
        toast.appendChild(close);
    }

    container.appendChild(toast);
    requestAnimationFrame(() => toast.classList.add('show'));
    if (timeout) timer = setTimeout(dismiss, timeout);
    return dismiss;
}

export function showError(error) {
    const message = error && error.message ? error.message : String(error);
    return showToast(message, { type: 'error', timeout: 8000 });
}

/** A confirm() replacement that matches the app's styling and is focus-safe. */
export function confirmDialog({ title, body, confirmLabel = 'Confirm',
                                cancelLabel = 'Cancel', tone = 'primary' }) {
    return new Promise((resolve) => {
        const dialog = document.getElementById('confirm-dialog');
        dialog.innerHTML = `
            <h2>${esc(title)}</h2>
            <div>${body}</div>
            <div class="dialog-actions">
                <button type="button" class="btn-ghost" data-action="cancel">${esc(cancelLabel)}</button>
                <button type="button" class="${tone === 'danger' ? 'btn-danger' : 'btn-primary'}"
                        data-action="confirm">${esc(confirmLabel)}</button>
            </div>`;
        const finish = (value) => {
            dialog.close();
            resolve(value);
        };
        dialog.querySelector('[data-action="cancel"]').addEventListener('click', () => finish(false));
        dialog.querySelector('[data-action="confirm"]').addEventListener('click', () => finish(true));
        dialog.addEventListener('cancel', () => resolve(false), { once: true });
        dialog.showModal();
        dialog.querySelector('[data-action="confirm"]').focus();
    });
}
