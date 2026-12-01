// Highlight labels are personal now: each person names and colors up to 9,
// and number keys 1–9 apply them in order. This module keeps the signed-in
// person's labels loaded and offers lookups.
import { api } from './api.js';

export const labels = $state({
	/** @type {{ id: number, name: string, color: string, key: string | null, count: number }[]} */
	list: [],
	/** @type {string[]} */
	palette: [],
	max: 9,
	loaded: false
});

/** CSS color for a palette name (defined in app.css as --pal-<name>). */
export const paint = (color) => `var(--pal-${color})`;

export const labelById = (id) => labels.list.find((l) => l.id === id) ?? null;
export const labelByKey = (key) => labels.list.find((l) => l.key === key) ?? null;

export async function loadLabels() {
	try {
		const r = await api.highlightLabels();
		labels.list = r.labels;
		labels.palette = r.palette;
		labels.max = r.max;
		labels.loaded = true;
	} catch {
		/* signed out or offline */
	}
}

/** Apply a labels response from any of the label-editing endpoints. */
export function setLabels(r) {
	labels.list = r.labels;
	labels.palette = r.palette;
	labels.max = r.max;
}
