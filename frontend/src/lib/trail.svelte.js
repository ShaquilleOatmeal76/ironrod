// The trail back: when you follow a link from one reading page to another
// (lesson -> chapter -> talk), we remember where you were, down to the scroll
// position, so one tap on "← Lesson" puts you back on the paragraph you left.
//
// Only reading pages count (/read/..., /doc/...). Paging through chapters of the
// same book doesn't add to the trail, and neither does the lesson bar's Next/Prev.
// Kept per browser tab (sessionStorage), like the browser's own back button.

import { goto } from '$app/navigation';

const KEY = 'ironrod:trail';
const MAX = 20;

/** @typedef {{ href: string, label: string, scroll: number }} Place */

export const trail = $state({
	/** @type {Place[]} */
	stack: load(),
	/** label of the page on screen now (set by the page) */
	current: ''
});

let skipNext = false;
/** @type {number|null} */
let restoreTo = null;

function load() {
	try {
		return JSON.parse(sessionStorage.getItem(KEY) || '[]');
	} catch {
		return [];
	}
}
function save() {
	try {
		sessionStorage.setItem(KEY, JSON.stringify(trail.stack));
	} catch {
		/* storage off */
	}
}

export const isReading = (path) => /^\/(read|doc)\//.test(path);
const bookOf = (path) => path.match(/^\/read\/[^/]+\/[^/]+/)?.[0] ?? null;

/** Pages call this with their title, so the trail can name them. */
export function setPlace(label) {
	trail.current = label;
}

/** The next navigation shouldn't add to the trail (lesson Next/Prev, the trail chip itself). */
export function quietly() {
	skipNext = true;
}

const scroller = () => /** @type {HTMLElement|null} */ (document.querySelector('.read-col'));

/** Called by the layout before every navigation. */
export function beforeNav(from, to, type) {
	const skip = skipNext;
	skipNext = false;
	if (!from || !to || skip) return;
	const a = from.url.pathname;
	const b = to.url.pathname;
	// starting fresh from the library, search, notes...: the old way back no longer applies
	if (!isReading(a) && isReading(b) && type !== 'popstate') {
		if (trail.stack.length) clearTrail();
		return;
	}
	if (!isReading(a) || !isReading(b) || a === b) return;
	if (type === 'popstate') {
		// the browser's back button: if it goes where the trail points, use it up
		const top = trail.stack.at(-1);
		if (top && top.href.split('#')[0] === b) {
			restoreTo = top.scroll;
			trail.stack.pop();
			save();
		}
		return;
	}
	if (bookOf(a) && bookOf(a) === bookOf(b)) return; // next/previous chapter
	trail.stack.push({ href: a + from.url.search, label: trail.current || a, scroll: scroller()?.scrollTop ?? 0 });
	if (trail.stack.length > MAX) trail.stack.shift();
	save();
}

/** Called by the layout after every navigation: put the scroll back if we're returning. */
export function afterNav() {
	if (restoreTo == null) return;
	const y = restoreTo;
	restoreTo = null;
	const started = performance.now();
	// the page loads its text first, and may scroll to the top when it does; keep trying briefly
	const step = () => {
		const el = scroller();
		if (el && el.scrollHeight - el.clientHeight >= y - 4) {
			el.scrollTop = y;
			if (Math.abs(el.scrollTop - y) < 4 && performance.now() - started > 150) return;
		}
		if (performance.now() - started < 2000) requestAnimationFrame(step);
	};
	requestAnimationFrame(step);
}

/** The chip: go back one step. */
export function goBack() {
	const top = trail.stack.pop();
	save();
	if (!top) return;
	restoreTo = top.scroll;
	skipNext = true;
	goto(top.href);
}

export function clearTrail() {
	trail.stack = [];
	save();
}
