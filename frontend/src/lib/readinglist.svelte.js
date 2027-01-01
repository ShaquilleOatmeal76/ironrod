// Shared state for the "read this week" list.
//  - version: bumped whenever it changes, so every button on the page agrees
//  - listed: doc ids on the list and not yet read (for the small + buttons in lists)
import { api } from '#lib/api.js';

export const readingList = $state({ version: 0, listed: /** @type {Set<number>} */ (new Set()), loaded: false });

let loading = /** @type {Promise<void> | null} */ (null);

/** Load the list once (and again after changes). */
export function loadListed(force = false) {
	if (loading && !force) return loading;
	loading = api.readingList().then(
		(l) => {
			readingList.listed = new Set([...l.this_week, ...l.later].map((i) => i.doc_id).filter(Boolean));
			readingList.loaded = true;
		},
		() => {}
	);
	return loading;
}

export function changed() {
	readingList.version++;
	if (readingList.loaded) loadListed(true);
}
