/**
 * The timeline scrubber.
 *
 * The history spans years and used to be drawn all at once, statically. This
 * walks through it in date order -- drag to a point in time, or press play to
 * watch the network build up.
 */
import { number, plural } from './format.js';

export class Timeline {
    constructor({ root, onChange }) {
        this.root = root;
        this.onChange = onChange;
        this.dates = [];
        this.flights = [];
        this.index = 0;
        this.playing = false;
        this.timer = null;

        this.slider = root.querySelector('#timeline-range');
        this.dateLabel = root.querySelector('#timeline-date');
        this.countLabel = root.querySelector('#timeline-count');
        this.playButton = root.querySelector('#timeline-play');
        this.resetButton = root.querySelector('#timeline-reset');
        this.startTick = root.querySelector('#timeline-start');
        this.endTick = root.querySelector('#timeline-end');

        this.slider.addEventListener('input', () => {
            this.stop();
            this.index = Number(this.slider.value);
            this.apply();
        });
        this.playButton.addEventListener('click', () => this.toggle());
        this.resetButton.addEventListener('click', () => {
            this.stop();
            this.index = this.dates.length - 1;
            this.slider.value = String(this.index);
            this.apply();
        });
    }

    setFlights(flights) {
        this.flights = flights.filter((flight) => flight.date).slice()
            .sort((a, b) => a.date.localeCompare(b.date));
        this.undated = flights.filter((flight) => !flight.date);
        this.dates = [...new Set(this.flights.map((flight) => flight.date))];

        const usable = this.dates.length > 1;
        this.root.classList.toggle('hidden', !usable);
        if (!usable) {
            this.onChange(flights, null);
            return;
        }
        this.slider.max = String(this.dates.length - 1);
        this.startTick.textContent = this.dates[0];
        this.endTick.textContent = this.dates[this.dates.length - 1];
        this.index = this.dates.length - 1;
        this.slider.value = String(this.index);
        this.apply();
    }

    /** Flights up to and including the current cut-off date. */
    apply() {
        if (!this.dates.length) return;
        const cutoff = this.dates[this.index];
        const atEnd = this.index === this.dates.length - 1;
        // Undated flights are only shown at the end of the timeline, since
        // there is no honest place to put them along it.
        const visible = this.flights.filter((flight) => flight.date <= cutoff)
            .concat(atEnd ? this.undated : []);

        this.dateLabel.textContent = atEnd ? 'All flights' : `Up to ${cutoff}`;
        this.countLabel.textContent =
            `${number(visible.length)} ${plural(visible.length, 'flight')}`;
        this.slider.setAttribute('aria-valuetext',
            `${cutoff}, ${visible.length} ${plural(visible.length, 'flight')}`);
        this.onChange(visible, atEnd ? null : cutoff);
    }

    toggle() {
        if (this.playing) this.stop();
        else this.play();
    }

    play() {
        if (this.dates.length < 2) return;
        // Restart from the beginning if we are already at the end.
        if (this.index >= this.dates.length - 1) this.index = 0;
        this.playing = true;
        this.playButton.textContent = '⏸ Pause';
        this.playButton.setAttribute('aria-pressed', 'true');
        const step = () => {
            if (!this.playing) return;
            this.index += 1;
            this.slider.value = String(this.index);
            this.apply();
            if (this.index >= this.dates.length - 1) {
                this.stop();
                return;
            }
            this.timer = setTimeout(step, this.interval());
        };
        this.timer = setTimeout(step, this.interval());
    }

    /** Pace the playback so a long history does not take minutes. */
    interval() {
        const total = Math.max(this.dates.length, 1);
        return Math.max(90, Math.min(600, 6000 / total));
    }

    stop() {
        this.playing = false;
        clearTimeout(this.timer);
        this.playButton.textContent = '▶ Play';
        this.playButton.setAttribute('aria-pressed', 'false');
    }
}
