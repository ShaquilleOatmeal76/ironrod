// Drag-to-reorder for a list, with mouse or touch.
//
// Put use:sortable={{ onmove, ondone }} on the list element. Each item needs
// data-sort-index="<its index>", and the part you grab needs data-sort-handle.
// While dragging, onmove(from, to) is called each time the item passes another
// one, so the list can reorder itself live; ondone() fires when it's dropped.
// (Every list that uses this also has ↑/↓ buttons, for keyboards and screen readers.)

/** @param {HTMLElement} list @param {{ onmove: (from: number, to: number) => void, ondone?: () => void }} opts */
export function sortable(list, opts) {
	let dragging = null; // { index, pointerId }

	function items() {
		return /** @type {HTMLElement[]} */ ([...list.querySelectorAll('[data-sort-index]')]);
	}

	function down(e) {
		const handle = /** @type {HTMLElement} */ (e.target).closest('[data-sort-handle]');
		if (!handle || !list.contains(handle)) return;
		const item = /** @type {HTMLElement} */ (handle.closest('[data-sort-index]'));
		if (!item) return;
		e.preventDefault();
		dragging = { index: Number(item.dataset.sortIndex), pointerId: e.pointerId };
		handle.setPointerCapture(e.pointerId);
		item.classList.add('sorting');
		list.classList.add('is-sorting');
	}

	function move(e) {
		if (!dragging || e.pointerId !== dragging.pointerId) return;
		for (const el of items()) {
			const i = Number(el.dataset.sortIndex);
			if (i === dragging.index) continue;
			const r = el.getBoundingClientRect();
			const over = e.clientY > r.top && e.clientY < r.bottom;
			const passed = i > dragging.index ? e.clientY > r.top + r.height / 2 : e.clientY < r.top + r.height / 2;
			if (over && passed) {
				opts.onmove(dragging.index, i);
				dragging.index = i;
				break;
			}
		}
	}

	function up(e) {
		if (!dragging || e.pointerId !== dragging.pointerId) return;
		dragging = null;
		list.querySelectorAll('.sorting').forEach((el) => el.classList.remove('sorting'));
		list.classList.remove('is-sorting');
		opts.ondone?.();
	}

	list.addEventListener('pointerdown', down);
	list.addEventListener('pointermove', move);
	list.addEventListener('pointerup', up);
	list.addEventListener('pointercancel', up);
	return {
		update(next) {
			opts = next;
		},
		destroy() {
			list.removeEventListener('pointerdown', down);
			list.removeEventListener('pointermove', move);
			list.removeEventListener('pointerup', up);
			list.removeEventListener('pointercancel', up);
		}
	};
}

/** Move one item in an array (returns a new array). */
export function moved(arr, from, to) {
	const out = [...arr];
	const [x] = out.splice(from, 1);
	out.splice(to, 0, x);
	return out;
}
