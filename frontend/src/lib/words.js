// Highlighting part of a verse: turn the browser's text selection into
// "verse 21, character 14 to verse 21, character 52", and back into marks.

/**
 * Where a point of the selection falls: the verse row it's in, and how many
 * characters of that verse's text come before it.
 * @param {Node} node @param {number} offset
 * @returns {{ n: number, off: number } | null}
 */
function locate(node, offset) {
	const el = node.nodeType === 1 ? /** @type {Element} */ (node) : node.parentElement;
	const row = el?.closest('li.vrow[data-n]');
	if (!row) return null;
	const text = row.querySelector('.text');
	if (!text) return null;
	const n = Number(row.getAttribute('data-n'));
	if (!text.contains(node)) {
		// in the verse number (before the text) or the badges (after it)
		const before = text.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_PRECEDING;
		return { n, off: before ? 0 : (text.textContent ?? '').length };
	}
	const r = document.createRange();
	r.setStart(text, 0);
	r.setEnd(node, offset);
	return { n, off: r.toString().length };
}

/**
 * The current text selection inside the verse list, or null.
 * @param {HTMLElement} list the <ol> of verses
 */
export function readSelection(list) {
	const sel = window.getSelection();
	if (!sel || sel.isCollapsed || sel.rangeCount === 0) return null;
	const r = sel.getRangeAt(0);
	if (!list.contains(r.commonAncestorContainer)) return null;
	const a = locate(r.startContainer, r.startOffset);
	const b = locate(r.endContainer, r.endOffset);
	if (!a || !b) return null;
	if (a.n === b.n && a.off === b.off) return null;
	const text = r.toString().trim();
	if (!text) return null;
	return { from: a, to: b, text };
}

/**
 * A verse's text cut into plain stretches and highlighted stretches.
 * @param {string} text @param {{ from: number, to: number, label_id: number }[]} marks
 * @returns {{ text: string, label_id?: number }[]}
 */
export function markSegments(text, marks = []) {
	if (!marks.length) return [{ text }];
	const sorted = [...marks].sort((x, y) => x.from - y.from);
	const out = [];
	let at = 0;
	for (const m of sorted) {
		const from = Math.max(m.from, at);
		const to = Math.min(m.to, text.length);
		if (to <= from) continue;
		if (from > at) out.push({ text: text.slice(at, from) });
		out.push({ text: text.slice(from, to), label_id: m.label_id });
		at = to;
	}
	if (at < text.length) out.push({ text: text.slice(at) });
	return out;
}
