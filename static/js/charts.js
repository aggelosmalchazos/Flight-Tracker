/**
 * Charts for the statistics tab.
 *
 * Conventions, applied uniformly:
 *  - One series: no legend box (the title names it) and a single sequential
 *    hue. Two or more: a legend is always present, so identity is never
 *    carried by colour alone.
 *  - Bars round only the data end (4px), anchored to the baseline.
 *  - Stacked segments carry a 2px surface-coloured gap.
 *  - Grid and axes are recessive; values and labels wear ink tokens, never
 *    the series colour.
 *  - Every chart has a table view beneath it, for screen readers and for
 *    anyone who wants the numbers.
 *  - No chart ever uses two y-scales.
 */
import { CABIN, HAUL, INK, MANUFACTURER, SEAT, SERIES, DEP_ARR, forNames } from './palette.js';
import { distance, distanceUnit, esc, number, toDisplayDistance } from './format.js';

Chart.defaults.color = INK.muted;
Chart.defaults.borderColor = INK.grid;
Chart.defaults.font.family = "system-ui, -apple-system, 'Segoe UI', sans-serif";
Chart.defaults.font.size = 11;
Chart.defaults.animation.duration = 400;
Chart.defaults.maintainAspectRatio = true;

const charts = new Map();

function titleBlock(text) {
    return {
        display: true,
        text,
        color: INK.primary,
        font: { size: 12, weight: '600' },
        padding: { bottom: 10 },
    };
}

const CATEGORY_AXIS = {
    ticks: { color: INK.muted },
    grid: { display: false },
    border: { color: INK.axis },
};

const VALUE_AXIS = {
    beginAtZero: true,
    ticks: { color: INK.muted, precision: 0 },
    grid: { color: INK.grid, drawTicks: false },
    border: { display: false },
};

/** Render (or re-render) a chart into a canvas id. */
function draw(canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return null;
    const existing = charts.get(canvasId);
    if (existing) existing.destroy();
    const chart = new Chart(canvas, config);
    charts.set(canvasId, chart);
    return chart;
}

/** Show or hide a chart's whole block, so empty data leaves no blank box. */
function setBlockVisible(canvasId, visible, captionText) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return false;
    const block = canvas.closest('.chart-wrapper');
    if (block) block.classList.toggle('hidden', !visible);
    if (visible && captionText) {
        const caption = block && block.querySelector('.chart-caption');
        if (caption) caption.textContent = captionText;
    }
    return visible;
}

/** The table view that accompanies every chart. */
function renderTable(canvasId, headers, rows) {
    const canvas = document.getElementById(canvasId);
    const block = canvas && canvas.closest('.chart-wrapper');
    const host = block && block.querySelector('.table-view');
    if (!host) return;
    host.innerHTML =
        `<summary>Show data table</summary><table><thead><tr>${
            headers.map((h) => `<th scope="col">${esc(h)}</th>`).join('')
        }</tr></thead><tbody>${
            rows.map((row) => `<tr>${
                row.map((cell, index) => (index === 0
                    ? `<th scope="row">${esc(cell)}</th>`
                    : `<td>${esc(cell)}</td>`)).join('')
            }</tr>`).join('')
        }</tbody></table>`;
}

function doughnutOptions(title) {
    return {
        plugins: {
            // Two or more slices always get a legend: identity must not rest
            // on colour alone.
            legend: {
                position: 'right',
                labels: { color: INK.secondary, boxWidth: 10, boxHeight: 10,
                          padding: 10, usePointStyle: true, pointStyle: 'circle' },
            },
            title: titleBlock(title),
            tooltip: {
                callbacks: {
                    label: (context) => {
                        const total = context.dataset.data.reduce((sum, v) => sum + v, 0);
                        const share = total ? Math.round((context.parsed / total) * 100) : 0;
                        return `${context.label}: ${number(context.parsed)} (${share}%)`;
                    },
                },
            },
        },
        cutout: '52%',
    };
}

function doughnutData(entries, colors) {
    return {
        labels: entries.map((entry) => entry.name),
        datasets: [{
            data: entries.map((entry) => entry.count),
            backgroundColor: entries.map((entry, index) => (
                colors instanceof Map ? colors.get(entry.name)
                    : (colors && colors[entry.name]) || SERIES[index % SERIES.length])),
            // A 2px surface ring separates adjacent slices.
            borderColor: INK.surface,
            borderWidth: 2,
        }],
    };
}

function renderDoughnut(canvasId, title, entries, colors, caption) {
    if (!setBlockVisible(canvasId, entries.length > 0, caption)) return;
    draw(canvasId, {
        type: 'doughnut',
        data: doughnutData(entries, colors),
        options: doughnutOptions(title),
    });
    const total = entries.reduce((sum, entry) => sum + entry.count, 0);
    renderTable(canvasId, [title, 'Flights', 'Share'], entries.map((entry) => [
        entry.name, number(entry.count),
        `${total ? Math.round((entry.count / total) * 100) : 0}%`,
    ]));
}

function renderSingleSeriesBar(canvasId, { title, labels, values, color = SERIES[0],
                                           valueLabel, caption, horizontal = false,
                                           tooltipFormat, tableHeaders, tableRows }) {
    if (!setBlockVisible(canvasId, values.some((v) => v > 0), caption)) return;
    draw(canvasId, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: valueLabel,
                data: values,
                backgroundColor: color,
                // Round only the data end, anchored to the baseline.
                borderRadius: 4,
                borderSkipped: horizontal ? 'left' : 'bottom',
                maxBarThickness: 34,
            }],
        },
        options: {
            indexAxis: horizontal ? 'y' : 'x',
            plugins: {
                // A single series needs no legend; the title names it.
                legend: { display: false },
                title: titleBlock(title),
                tooltip: {
                    callbacks: {
                        label: (context) => (tooltipFormat
                            ? tooltipFormat(context)
                            : `${number(context.parsed[horizontal ? 'x' : 'y'])} ${valueLabel}`),
                    },
                },
            },
            scales: horizontal
                ? { x: VALUE_AXIS, y: CATEGORY_AXIS }
                : { x: CATEGORY_AXIS, y: VALUE_AXIS },
        },
    });
    renderTable(canvasId, tableHeaders || [title, valueLabel],
        tableRows || labels.map((label, index) => [label, number(values[index])]));
}

// --- the dashboard -------------------------------------------------------

export function renderCharts(stats) {
    const { series, breakdowns, totals } = stats;

    renderDistanceByYear(series);
    renderCumulative(series);
    renderAirportTraffic(breakdowns);
    renderDoughnut('chart-airlines', 'Airlines', breakdowns.airlines,
        forNames(breakdowns.airlines.map((entry) => entry.name)),
        'Top five by number of flights; the rest are grouped as Other.');
    renderDoughnut('chart-families', 'Aircraft families', breakdowns.aircraft_families,
        forNames(breakdowns.aircraft_families.map((entry) => entry.name)),
        'Variants are grouped: an A320neo and an A321 are both the A320 family.');
    renderDoughnut('chart-manufacturers', 'Manufacturers', breakdowns.manufacturers,
        MANUFACTURER, null);
    renderDoughnut('chart-haul', 'Haul', breakdowns.hauls, HAUL,
        'Long haul is 3,700 km or more, following the DEFRA banding.');
    renderDoughnut('chart-cabin', 'Cabin', breakdowns.cabins, CABIN, null);
    renderDoughnut('chart-seatpos', 'Window, middle or aisle',
        breakdowns.seat_positions, SEAT,
        'Derived from the seat letter and the aircraft’s cabin layout.');
    renderSeasonality(series);
    renderWeekday(series);
    renderDepartureHours(series);
    renderCarbon(series, totals);
}

function renderDistanceByYear(series) {
    const years = series.years || [];
    renderSingleSeriesBar('chart-years', {
        title: `Distance by year (${distanceUnit()})`,
        labels: years.map((year) => String(year.year)),
        values: years.map((year) => Math.round(toDisplayDistance(year.distance_km))),
        valueLabel: distanceUnit(),
        caption: 'Years with no flights are shown as gaps rather than dropped '
            + 'from the axis.',
        tooltipFormat: (context) => {
            const year = years[context.dataIndex];
            return `${distance(year.distance_km)} over ${number(year.flights)} `
                + `${year.flights === 1 ? 'flight' : 'flights'}`;
        },
        tableHeaders: ['Year', distanceUnit(), 'Flights', 'New airports'],
        tableRows: years.map((year) => [
            String(year.year), number(Math.round(toDisplayDistance(year.distance_km))),
            number(year.flights), number(year.new_airports),
        ]),
    });
}

function renderCumulative(series) {
    const points = series.cumulative_distance || [];
    if (!setBlockVisible('chart-cumulative', points.length > 1,
        'Every flight you have logged, adding up over time.')) return;
    draw('chart-cumulative', {
        type: 'line',
        data: {
            labels: points.map((point) => point.date),
            datasets: [{
                label: distanceUnit(),
                data: points.map((point) => toDisplayDistance(point.distance_km)),
                borderColor: SERIES[0],
                backgroundColor: 'rgba(57, 135, 229, 0.14)',
                borderWidth: 2,
                fill: true,
                // A point per flight would be noise; the crosshair tooltip
                // carries the detail instead.
                pointRadius: 0,
                pointHoverRadius: 5,
                pointHoverBackgroundColor: SERIES[0],
                pointHoverBorderColor: INK.surface,
                pointHoverBorderWidth: 2,
                tension: 0,
                stepped: true,
            }],
        },
        options: {
            plugins: {
                legend: { display: false },
                title: titleBlock(`Distance flown, cumulative (${distanceUnit()})`),
                tooltip: {
                    mode: 'index',
                    intersect: false,
                    callbacks: {
                        title: (items) => items[0].label,
                        label: (context) => distance(
                            points[context.dataIndex].distance_km),
                    },
                },
            },
            interaction: { mode: 'index', intersect: false },
            scales: {
                x: { ...CATEGORY_AXIS, ticks: { color: INK.muted, maxTicksLimit: 6 } },
                y: VALUE_AXIS,
            },
        },
    });
    renderTable('chart-cumulative', ['Date', `Cumulative ${distanceUnit()}`],
        points.map((point) => [point.date,
            number(Math.round(toDisplayDistance(point.distance_km)))]));
}

function renderAirportTraffic(breakdowns) {
    const rows = breakdowns.airport_traffic || [];
    if (!setBlockVisible('chart-airports', rows.length > 0,
        'Split by direction, so a one-way hub looks different from a base you '
        + 'always return to.')) return;
    draw('chart-airports', {
        type: 'bar',
        data: {
            labels: rows.map((row) => row.name),
            datasets: [
                {
                    label: 'Departures',
                    data: rows.map((row) => row.departures),
                    backgroundColor: DEP_ARR[0],
                    borderColor: INK.surface,
                    borderWidth: 2,       // 2px surface gap between segments
                    borderRadius: 4,
                    borderSkipped: 'left',
                    maxBarThickness: 26,
                },
                {
                    label: 'Arrivals',
                    data: rows.map((row) => row.arrivals),
                    backgroundColor: DEP_ARR[1],
                    borderColor: INK.surface,
                    borderWidth: 2,
                    borderRadius: 4,
                    borderSkipped: 'left',
                    maxBarThickness: 26,
                },
            ],
        },
        options: {
            indexAxis: 'y',
            plugins: {
                // Two series, so the legend is mandatory.
                legend: {
                    position: 'bottom',
                    labels: { color: INK.secondary, boxWidth: 10, boxHeight: 10,
                              usePointStyle: true, pointStyle: 'circle', padding: 12 },
                },
                title: titleBlock('Busiest airports'),
                tooltip: { callbacks: { label: (context) =>
                    `${context.dataset.label}: ${number(context.parsed.x)}` } },
            },
            scales: {
                x: { ...VALUE_AXIS, stacked: true },
                y: { ...CATEGORY_AXIS, stacked: true },
            },
        },
    });
    renderTable('chart-airports', ['Airport', 'Departures', 'Arrivals', 'Total'],
        rows.map((row) => [row.name, number(row.departures),
            number(row.arrivals), number(row.count)]));
}

function renderSeasonality(series) {
    const months = series.months || [];
    renderSingleSeriesBar('chart-months', {
        title: 'Flights by month',
        labels: months.map((month) => month.name),
        values: months.map((month) => month.count),
        color: SERIES[2],
        valueLabel: 'flights',
        caption: 'All years combined, so a travel season shows up as a bulge.',
        tableHeaders: ['Month', 'Flights'],
    });
}

function renderWeekday(series) {
    const days = series.weekdays || [];
    renderSingleSeriesBar('chart-weekdays', {
        title: 'Flights by day of the week',
        labels: days.map((day) => day.name),
        values: days.map((day) => day.count),
        color: SERIES[2],
        valueLabel: 'flights',
        tableHeaders: ['Day', 'Flights'],
    });
}

function renderDepartureHours(series) {
    const hours = series.departure_hours || [];
    renderSingleSeriesBar('chart-hours', {
        title: 'Departure time of day',
        labels: hours.map((hour) => String(hour.hour).padStart(2, '0')),
        values: hours.map((hour) => hour.count),
        color: SERIES[3],
        valueLabel: 'flights',
        caption: 'Local time at the departure airport. Add departure times to '
            + 'your flights to fill this in.',
        tableHeaders: ['Hour', 'Flights'],
    });
}

function renderCarbon(series, totals) {
    const years = (series.years || []).filter((year) => year.co2_kg > 0);
    renderSingleSeriesBar('chart-carbon', {
        title: 'Estimated CO₂e by year (kg)',
        labels: years.map((year) => String(year.year)),
        values: years.map((year) => Math.round(year.co2_kg)),
        color: SERIES[1],
        valueLabel: 'kg CO₂e',
        caption: `About ${number(totals.co2_car_km)} ${distanceUnit() === 'mi'
            ? 'miles' : 'km'} of driving in total. Per-passenger estimates from `
            + 'the DEFRA conversion factors, including the extra warming effect '
            + 'of emissions at altitude.',
        tableHeaders: ['Year', 'kg CO2e'],
    });
}
