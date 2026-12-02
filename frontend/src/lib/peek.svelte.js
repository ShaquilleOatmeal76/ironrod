// "Peek": open a scripture reference in a sheet over the page you're reading,
// instead of leaving it. One peek at a time; the Peek component in the layout shows it.

export const peek = $state({
	open: false,
	start: 0,
	end: 0,
	/** what was tapped, shown while the verses load ("Alma 32:21") */
	label: ''
});

/** @param {{ start_verse_id: number, end_verse_id?: number|null, label?: string, text?: string }} ref */
export function openPeek(ref) {
	peek.start = ref.start_verse_id;
	peek.end = ref.end_verse_id ?? ref.start_verse_id;
	peek.label = ref.label ?? ref.text ?? '';
	peek.open = true;
}

export function closePeek() {
	peek.open = false;
}

const CHURCH = 'https://www.churchofjesuschrist.org/study';

/**
 * Where a link from a talk or lesson goes: a scripture reference peeks; a page
 * we've imported opens here; anything else opens the Church site in a new tab.
 * @returns {{ peek: true } | { href: string, external: boolean }}
 */
export function linkTarget(link) {
	if (link.kind === 'scripture' && link.start_verse_id) return { peek: true };
	if (link.doc_id) return { href: `/doc/${link.doc_id}`, external: false };
	if (link.kind === 'web') return { href: link.uri, external: true };
	return { href: `${CHURCH}${link.uri}?lang=eng`, external: true };
}

/**
 * Split a paragraph into plain text and links, finding each link's words in
 * order. Links whose words can't be found are left out of the text (they
 * still show as chips elsewhere).
 * @returns {{ text: string, link?: any }[]}
 */
export function segments(text, links = []) {
	const out = [];
	let at = 0;
	for (const link of links) {
		if (!link.text) continue;
		const i = text.indexOf(link.text, at);
		if (i < 0) continue;
		if (i > at) out.push({ text: text.slice(at, i) });
		out.push({ text: link.text, link });
		at = i + link.text.length;
	}
	if (at < text.length) out.push({ text: text.slice(at) });
	return out;
}
